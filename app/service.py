"""业务逻辑：查价、关注、价格记录与定时刷新。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings
from .db import Database
from .uniqlo import (
    ProductNotFound,
    UniqloClient,
    UpstreamError,
    normalize_image_url,
    normalize_search_item,
    sniff_image_type,
)

logger = logging.getLogger(__name__)

PAGE_SIZE = 20
MAX_PAGE = 50


def compute_price_stats(snapshots: List[Dict[str, Any]]) -> Dict[str, Any]:
    """根据按时间升序的快照计算跟踪期间的价位统计。"""
    if not snapshots:
        return {
            "first_price": None,
            "last_price": None,
            "previous_price": None,
            "lowest_price": None,
            "highest_price": None,
            "lowest_at": None,
            "price_changed_at": None,
            "tracking_since": None,
            "last_record_at": None,
            "price_change": None,
            "trend": "new",
            "at_lowest": False,
            "snapshot_count": 0,
        }

    prices = [float(item["price"]) for item in snapshots]
    last_price = prices[-1]
    previous_price: Optional[float] = None
    for item in reversed(snapshots[:-1]):
        if float(item["price"]) != last_price:
            previous_price = item["price"]
            break

    price_changed_at: Optional[int] = None
    for index in range(len(snapshots) - 1, 0, -1):
        if float(snapshots[index]["price"]) != float(snapshots[index - 1]["price"]):
            price_changed_at = int(snapshots[index]["captured_at"])
            break

    lowest_price = min(prices)
    highest_price = max(prices)
    lowest_at = next(
        int(item["captured_at"]) for item in snapshots if float(item["price"]) == lowest_price
    )
    price_change = None
    trend = "new"
    if previous_price is not None:
        change = round(last_price - float(previous_price), 2)
        if change.is_integer():
            change = int(change)
        price_change = change
        trend = "down" if change < 0 else "up" if change > 0 else "same"

    def clean(value: float) -> Any:
        return int(value) if float(value).is_integer() else round(float(value), 2)

    return {
        "first_price": snapshots[0]["price"],
        "last_price": snapshots[-1]["price"],
        "previous_price": previous_price,
        "lowest_price": clean(lowest_price),
        "highest_price": clean(highest_price),
        "lowest_at": lowest_at,
        "price_changed_at": price_changed_at,
        "tracking_since": int(snapshots[0]["captured_at"]),
        "last_record_at": int(snapshots[-1]["captured_at"]),
        "price_change": price_change,
        "trend": trend,
        "at_lowest": last_price <= lowest_price,
        "snapshot_count": len(snapshots),
    }


class PriceService:
    def __init__(self, settings: Settings, db: Database, upstream: UniqloClient):
        self.settings = settings
        self.db = db
        self.upstream = upstream
        self.next_refresh_at: Optional[int] = None
        self._refresh_lock = asyncio.Lock()

    async def search(self, query: str, page: int = 1) -> Dict[str, Any]:
        query = " ".join((query or "").split())
        if not query:
            raise ValueError("请输入货号或关键词")
        if len(query) > 60:
            raise ValueError("搜索内容过长，请输入货号或简短关键词")
        page = max(1, min(int(page or 1), MAX_PAGE))

        raw_items, total = await self.upstream.search(query, page=page, page_size=PAGE_SIZE)
        items: List[Dict[str, Any]] = []
        for raw in raw_items:
            normalized = normalize_search_item(raw)
            if normalized is not None:
                items.append(normalized)

        exact = bool(query.isdigit() and len(query) == 6)
        if exact:
            matched = [item for item in items if item["code"] == query]
            if matched:
                items = matched
                total = len(matched)
            else:
                # 六位货号没有精确命中时，退化为官网给出的相关结果。
                exact = False

        following_ids = self.db.list_following_ids()
        for item in items:
            item["followed"] = item["product_id"] in following_ids

        has_more = (not exact) and (page * PAGE_SIZE < total)
        return {
            "query": query,
            "page": page,
            "page_size": PAGE_SIZE,
            "total": total,
            "has_more": has_more,
            "exact": exact,
            "items": items,
        }

    def _save_payload(self, payload: Dict[str, Any], now: int) -> bool:
        product = payload["product"]
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        self.db.upsert_product(product, serialized, now)
        stock = payload["stock_summary"]
        snapshot = {
            "price": product["price"],
            "origin_price": product.get("origin_price"),
            "label": product.get("label") or "",
            "status_label": product.get("status_label") or "",
            "available_skus": stock.get("available_skus"),
            "total_skus": stock.get("total_skus"),
            "stock_total": stock.get("total_stock"),
            "in_stock": bool(stock.get("has_stock")),
        }
        return self.db.record_snapshot_if_changed(product["product_id"], snapshot, now)

    async def fetch_and_store_detail(self, product_id: str) -> Dict[str, Any]:
        payload = await self.upstream.fetch_product(product_id)
        now = int(time.time())
        self._save_payload(payload, now)
        return payload

    async def get_product_detail(self, product_id: str) -> Dict[str, Any]:
        stale = False
        warning: Optional[str] = None
        try:
            payload = await self.fetch_and_store_detail(product_id)
        except UpstreamError as exc:
            row = self.db.get_product(product_id)
            if not row or not row.get("detail_json"):
                raise
            logger.warning("官网查询失败，返回缓存商品 %s：%s", product_id, exc.message)
            try:
                payload = json.loads(row["detail_json"])
            except (TypeError, ValueError):
                raise exc
            stale = True
            warning = exc.message

        row = self.db.get_product(product_id) or {}
        product = dict(payload["product"])
        product["following"] = bool(row.get("following"))
        product["followed_at"] = row.get("followed_at")
        product["first_seen_at"] = row.get("first_seen_at")
        product["updated_at"] = row.get("updated_at")

        history = self.db.get_snapshots(product_id)
        stats = compute_price_stats(history)
        return {
            "product": product,
            "skus": payload.get("skus") or [],
            "colors": payload.get("colors") or [],
            "stock_summary": payload.get("stock_summary") or {},
            "history": history,
            "stats": stats,
            "stale": stale,
            "warning": warning,
        }

    async def follow(self, product_id: str) -> Dict[str, Any]:
        try:
            await self.fetch_and_store_detail(product_id)
        except UpstreamError:
            # 已经查询过、有缓存时，允许在官网暂时不可访问时先加上关注。
            existing = self.db.get_product(product_id)
            if not existing or not existing.get("detail_json"):
                raise
        now = int(time.time())
        updated = self.db.set_following(product_id, True, now)
        if not updated:
            raise ProductNotFound("没有找到这件商品")
        return {
            "following": True,
            "product_id": product_id,
            "following_count": len(self.db.list_following_ids()),
        }

    def unfollow(self, product_id: str) -> Dict[str, Any]:
        self.db.set_following(product_id, False, int(time.time()))
        return {
            "following": False,
            "product_id": product_id,
            "following_count": len(self.db.list_following_ids()),
        }

    def _summary_from_row(self, row: Dict[str, Any]) -> Dict[str, Any]:
        try:
            detail = json.loads(row.get("detail_json") or "{}")
        except (TypeError, ValueError):
            detail = {}
        stock = detail.get("stock_summary") if isinstance(detail, dict) else None
        stock = stock if isinstance(stock, dict) else {}
        total_skus = int(stock.get("total_skus") or 0)
        available_skus = int(stock.get("available_skus") or 0)
        has_stock = bool(stock.get("has_stock"))
        if not stock:
            stock_state = "库存未知"
        elif total_skus == 0:
            stock_state = "暂无尺码"
        elif available_skus == 0:
            stock_state = "全部无货"
        elif available_skus >= total_skus:
            stock_state = "尺码齐全"
        else:
            stock_state = "部分有货"

        history = self.db.get_snapshots(row["product_id"])
        stats = compute_price_stats(history)
        return {
            "product_id": row["product_id"],
            "code": row["code"],
            "name": row["name"],
            "full_name": row["full_name"],
            "gender": row["gender"],
            "season": row["season"],
            "price": row["price"],
            "max_price": row.get("max_price"),
            "origin_price": row.get("origin_price"),
            "discount": row.get("discount"),
            "label": row.get("label") or "",
            "status_label": row.get("status_label") or "",
            "promo_begin": row.get("promo_begin"),
            "promo_end": row.get("promo_end"),
            "is_new": bool(row.get("is_new")),
            "image_url": row.get("image_url") or "",
            "product_url": row.get("product_url") or "",
            "following": bool(row.get("following")),
            "followed_at": row.get("followed_at"),
            "first_seen_at": row.get("first_seen_at"),
            "updated_at": row.get("updated_at"),
            "history_count": len(history),
            "stock": {
                "has_stock": has_stock,
                "available_skus": available_skus,
                "total_skus": total_skus,
                "label": stock_state,
            },
            "stats": stats,
        }

    def watchlist(self) -> Dict[str, Any]:
        rows = self.db.list_following()
        items = [self._summary_from_row(row) for row in rows]
        # 有降价的排在前面，其次按关注时间（SQL 已按关注时间倒序）。
        items.sort(key=lambda item: (0 if item["stats"].get("trend") == "down" else 1))
        return {"items": items, "count": len(items), "generated_at": int(time.time())}

    def status(self) -> Dict[str, Any]:
        watchlist = self.watchlist()
        items = watchlist["items"]
        in_stock = sum(1 for item in items if item["stock"]["has_stock"])
        dropped = sum(1 for item in items if item["stats"].get("trend") == "down")
        at_lowest = sum(
            1
            for item in items
            if item["stats"].get("at_lowest") and item["stats"].get("trend") != "new"
        )
        last_refresh = self.db.get_last_refresh()
        return {
            "watchlist_count": len(items),
            "in_stock_count": in_stock,
            "out_of_stock_count": max(0, len(items) - in_stock),
            "dropped_count": dropped,
            "at_lowest_count": at_lowest,
            "snapshot_count": self.db.count_snapshots(),
            "last_refresh": last_refresh,
            "refresh_interval": self.settings.refresh_interval,
            "scheduler_enabled": self.settings.scheduler_enabled,
            "next_refresh_at": self.next_refresh_at,
            "now": int(time.time()),
        }

    async def get_image(self, url: str) -> Tuple[bytes, str]:
        """商品图代理：只代理官网图床、校验图片格式，并缓存到 data/cache/images。"""
        normalized = normalize_image_url(url)
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        cache_dir = self.settings.data_dir / "cache" / "images"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / (digest + ".img")
        if cache_file.is_file():
            try:
                cached = cache_file.read_bytes()
                cached_type = sniff_image_type(cached)
                if cached_type:
                    return cached, cached_type
            except OSError:
                pass
        data, media_type = await self.upstream.fetch_image(normalized)
        try:
            tmp_file = cache_file.with_name(cache_file.name + "." + str(os.getpid()) + ".tmp")
            tmp_file.write_bytes(data)
            os.replace(tmp_file, cache_file)
        except OSError:
            logger.warning("写入商品图缓存失败：%s", normalized)
        return data, media_type

    async def refresh_watchlist(self, trigger: str = "manual") -> Dict[str, Any]:
        async with self._refresh_lock:
            started_at = int(time.time())
            rows = self.db.list_following()
            total = len(rows)
            run_id = self.db.create_refresh_run(trigger, started_at, total)
            semaphore = asyncio.Semaphore(2)

            async def worker(row: Dict[str, Any]) -> Dict[str, Any]:
                async with semaphore:
                    try:
                        await self.fetch_and_store_detail(row["product_id"])
                        return {"ok": True}
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:  # 单件失败不影响其它关注商品
                        message = exc.message if isinstance(exc, UpstreamError) else "刷新失败，请稍后重试"
                        logger.warning("刷新商品 %s 失败：%s", row["product_id"], exc)
                        return {"ok": False, "message": message}

            tasks = [asyncio.create_task(worker(row)) for row in rows]
            succeeded = 0
            failed = 0
            errors: List[Dict[str, Any]] = []
            try:
                results = await asyncio.gather(*tasks)
                for row, result in zip(rows, results):
                    if result.get("ok"):
                        succeeded += 1
                    else:
                        failed += 1
                        errors.append(
                            {
                                "product_id": row["product_id"],
                                "code": row["code"],
                                "name": row["name"],
                                "message": result.get("message") or "刷新失败",
                            }
                        )
            except asyncio.CancelledError:
                for task in tasks:
                    task.cancel()
                self.db.finish_refresh_run(run_id, int(time.time()), 0, 0, "cancelled")
                raise

            finished_at = int(time.time())
            error_summary = "; ".join(
                f"{item['code'] or item['name'] or item['product_id']}: {item['message']}"
                for item in errors[:5]
            )
            self.db.finish_refresh_run(run_id, finished_at, succeeded, failed, error_summary or None)
            self.next_refresh_at = finished_at + self.settings.refresh_interval
            return {
                "run_id": run_id,
                "trigger": trigger,
                "total": total,
                "succeeded": succeeded,
                "failed": failed,
                "started_at": started_at,
                "finished_at": finished_at,
                "errors": errors,
            }


async def scheduler_loop(service: PriceService) -> None:
    """进程内定时器：刷新间隔由 UQ_REFRESH_INTERVAL 控制，默认 6 小时。"""
    logger.info("自动刷新任务已启动，每 %s 秒检查一次", service.settings.refresh_interval)
    # 没有历史刷新记录时，首次运行时间必须是固定值；否则每次循环都会重新计算
    # now + 8，delay 永远大于 0，自动刷新就永远不会真正触发。
    first_run_at = int(time.time()) + 8
    while True:
        try:
            now = int(time.time())
            last = service.db.get_last_refresh()
            if last and last.get("finished_at"):
                next_at = int(last["finished_at"]) + service.settings.refresh_interval
            else:
                # 首次启动后稍等几秒再跑第一次，不阻塞服务启动。
                next_at = first_run_at
            service.next_refresh_at = next_at
            delay = next_at - now
            if delay > 0:
                await asyncio.sleep(min(delay, 30))
                continue
            if service._refresh_lock.locked():
                await asyncio.sleep(5)
                continue
            logger.info("开始自动刷新关注商品")
            result = await service.refresh_watchlist(trigger="auto")
            logger.info(
                "自动刷新完成：共 %s 件，成功 %s，失败 %s",
                result["total"],
                result["succeeded"],
                result["failed"],
            )
        except asyncio.CancelledError:
            logger.info("自动刷新任务已停止")
            raise
        except Exception:
            logger.exception("自动刷新任务发生异常")
            service.next_refresh_at = int(time.time()) + service.settings.refresh_interval
            await asyncio.sleep(60)
