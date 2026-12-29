"""业务逻辑：查价、关注、价格记录与定时刷新。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .config import Settings
from .db import Database
from .github_sync import GitHubDataSync
from .uniqlo import (
    ProductNotFound,
    UniqloClient,
    UpstreamError,
    normalize_image_url,
    normalize_search_item,
    product_url,
    sniff_image_type,
)

logger = logging.getLogger(__name__)

PAGE_SIZE = 20
MAX_PAGE = 50
# 北京时间固定 UTC+8，无夏令时；用固定偏移避免依赖系统 tzdata（Windows 开发环境也能直接跑）。
BEIJING_TZ = timezone(timedelta(hours=8))
DEAL_LABELS = ("time_doptimal", "concessional_rate")
DEAL_PAGE_SIZE = 100
DEAL_GOOD_MAX = 0.50   # ≤5折：好价购买
DEAL_NEEDED_MAX = 0.70  # 5～7折：按需购买；>7折：谨慎购买
DEAL_TIER_LABELS = {"good": "好价购买", "needed": "按需购买", "cautious": "谨慎购买"}
DEAL_GENDER_ORDER = ("女装", "男装", "童装", "婴幼儿")

# 按商品名称关键词归到具体品类，优先匹配更明确的品类；官网没有返回统一的单品类名称。
DEAL_CATEGORY_RULES = (
    ("袜子/配件", ("袜", "连裤袜", "帽子", "围巾", "手套", "背包", "拎包", "挎包", "包袋", "皮带", "腰带", "太阳镜", "眼镜", "袖套", "配件", "挂件", "玩偶", "雨伞")),
    ("家居生活", ("毛毯", "毛巾", "浴巾", "床品", "被套", "枕头", "枕套", "地垫", "抱枕", "收纳")),
    ("婴幼儿连体衣", ("爬爬服", "包臀衣", "连体衣", "哈衣", "蝴蝶衣", "新生儿服装", "生育贺礼")),
    ("连衣裙", ("连衣裙",)),
    ("裙装", ("半身裙", "短裙", "长裙", "裙裤", "半裙", "裙")),
    ("羽绒服/棉服", ("羽绒", "棉服", "空气棉", "PUFFTECH", "新世代科技棉服")),
    ("外套", ("外套", "茄克", "夹克", "风衣", "大衣", "西装", "派克", "冲锋衣", "斗篷")),
    ("内衣/家居服", ("起居", "睡衣", "家居", "浴袍", "内衣", "内裤", "无痕短裤", "平脚短裤", "针织短裤", "文胸", "BRA", "胸罩", "背心", "吊带", "打底裤", "紧身裤", "套装")),
    ("裤装", ("裤",)),
    ("POLO衫", ("POLO",)),
    ("衬衫", ("衬衫",)),
    ("卫衣/运动衫", ("卫衣", "运动衫", "连帽衫", "运动开衫", "套头衫", "半拉链")),
    ("T恤", ("T恤", "UT")),
    ("针织衫/开衫", ("针织", "开衫", "毛衣", "羊绒", "美利奴", "舒芙蕾")),
)


def next_daily_deal_ts(now_ts: int, hour: int, minute: int) -> int:
    """返回 now_ts 之后下一个北京时间 hour:minute 的时间戳。"""
    now_dt = datetime.fromtimestamp(int(now_ts), BEIJING_TZ)
    scheduled = now_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if int(scheduled.timestamp()) <= int(now_ts):
        scheduled += timedelta(days=1)
    return int(scheduled.timestamp())


def classify_deal(price: Any, origin_price: Any) -> Optional[str]:
    """按官网原价折扣力度分三档；无折扣/数据异常返回 None。"""
    current = _num(price)
    origin = _num(origin_price)
    if current is None or origin is None or current <= 0 or origin <= 0 or current >= origin:
        return None
    ratio = float(current) / float(origin)
    if ratio <= DEAL_GOOD_MAX:
        return "good"
    if ratio <= DEAL_NEEDED_MAX:
        return "needed"
    return "cautious"


def classify_deal_gender(gender: Any) -> str:
    """把官网的适用人群归并为女装 / 男装 / 童装 / 婴幼儿。"""
    text = str(gender or "")
    if "婴" in text or "幼儿" in text:
        return "婴幼儿"
    if "童" in text:
        return "童装"
    if "男" in text and "女" in text:
        return "男女同款"
    if "女" in text:
        return "女装"
    if "男" in text:
        return "男装"
    return "其他"


def classify_deal_category(name: Any) -> str:
    """根据官网商品名称归到具体品类，用于折扣页的品类筛选。"""
    text = str(name or "").upper()
    for category, keywords in DEAL_CATEGORY_RULES:
        for keyword in keywords:
            if keyword.upper() in text:
                return category
    return "其他"


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(number) if number.is_integer() else round(number, 2)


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
        self.next_deals_at: Optional[int] = None
        self._refresh_lock = asyncio.Lock()
        self._deals_lock = asyncio.Lock()
        self._github_sync_lock = asyncio.Lock()
        self.github_sync = GitHubDataSync(settings, db)
        self.github_sync_status: Dict[str, Any] = {
            "enabled": self.github_sync.enabled,
            "last_attempt_at": None,
            "last_success_at": None,
            "last_commit": None,
            "last_branch": self.github_sync.branch if self.github_sync.enabled else None,
            "last_error": None,
        }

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
        # 兼容旧数据：官网详情页需要内部 productCode，统一按 product_id 生成正确链接。
        product["product_url"] = product_url(product_id)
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
            "product_url": product_url(row["product_id"]),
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
        last_deal_run = self.db.get_last_deal_run(successful_only=True)
        deals_summary = None
        if last_deal_run and last_deal_run.get("scan_date"):
            deals_summary = {
                "scan_date": last_deal_run["scan_date"],
                "captured_at": last_deal_run.get("finished_at"),
                "total": int(last_deal_run.get("saved") or 0),
                "counts": {
                    "good": int(last_deal_run.get("good_count") or 0),
                    "needed": int(last_deal_run.get("needed_count") or 0),
                    "cautious": int(last_deal_run.get("cautious_count") or 0),
                },
            }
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
            "deals_interval": self.settings.deals_interval,
            "deals_schedule": f"{self.settings.deals_hour:02d}:{self.settings.deals_minute:02d}",
            "next_deals_at": self.next_deals_at,
            "deals": deals_summary,
            "github_sync": dict(self.github_sync_status),
            "now": int(time.time()),
        }

    async def sync_deals_to_github(self) -> Optional[Dict[str, Any]]:
        """把公开折扣快照同步到 GitHub data 分支；失败只记录状态，不影响网站和本地扫描。"""
        if not self.github_sync.enabled:
            return None
        async with self._github_sync_lock:
            self.github_sync_status["last_attempt_at"] = int(time.time())
            try:
                result = await asyncio.to_thread(self.github_sync.sync)
                self.github_sync_status["last_success_at"] = int(time.time())
                self.github_sync_status["last_commit"] = result.get("commit")
                self.github_sync_status["last_branch"] = result.get("branch") or self.github_sync.branch
                self.github_sync_status["last_error"] = None
                if result.get("synced"):
                    logger.info(
                        "公开折扣快照已同步 GitHub %s 分支（%s）：最新日期 %s，共 %s 天快照",
                        result.get("branch"),
                        result.get("commit"),
                        result.get("latest_date"),
                        result.get("snapshot_count"),
                    )
                else:
                    logger.info("GitHub %s 分支已是最新，无需推送", result.get("branch"))
                return result
            except Exception as exc:
                message = str(exc)[:500]
                self.github_sync_status["last_error"] = message
                logger.warning("同步公开折扣快照到 GitHub 失败：%s", message)
                return {"enabled": True, "synced": False, "error": message}

    async def sync_github_on_startup(self) -> None:
        """服务启动后补做一次同步，用于初始接入或上次推送失败后的恢复。"""
        if not self.github_sync.enabled:
            return
        await asyncio.sleep(5)
        try:
            if not self.db.get_deal_dates():
                return
            await self.sync_deals_to_github()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("启动时同步公开折扣快照失败：%s", exc)

    async def scan_deals(self, trigger: str = "auto") -> Dict[str, Any]:
        """每天扫描官网当前限时特优 / 超值精选商品，按折扣力度分三档保存。"""
        async with self._deals_lock:
            started_at = int(time.time())
            run_id = self.db.create_deal_run(trigger, started_at)
            try:
                by_id: Dict[str, Dict[str, Any]] = {}
                for identity in DEAL_LABELS:
                    page = 1
                    fetched = 0
                    while page <= 50:
                        raw_items, total, effective_page_size = await self.upstream.search_by_identity(
                            identity, page=page, page_size=DEAL_PAGE_SIZE
                        )
                        if not raw_items:
                            break
                        for raw in raw_items:
                            item = normalize_search_item(raw)
                            if item is None:
                                continue
                            tier = classify_deal(item.get("price"), item.get("origin_price"))
                            if tier is None:
                                continue
                            product_id = item["product_id"]
                            # 同一商品若同时出现在两类促销里，保留先处理的限时特优标签。
                            if product_id not in by_id:
                                item["tier"] = tier
                                item["gender_group"] = classify_deal_gender(item.get("gender"))
                                item["category"] = classify_deal_category(item.get("name"))
                                by_id[product_id] = item
                        fetched += len(raw_items)
                        if fetched >= total:
                            break
                        page += 1
                        await asyncio.sleep(0.2)
                items = list(by_id.values())
                if not items:
                    raise UpstreamError("官网当前没有返回可用的折扣商品")
                good_count = sum(1 for item in items if item["tier"] == "good")
                needed_count = sum(1 for item in items if item["tier"] == "needed")
                cautious_count = sum(1 for item in items if item["tier"] == "cautious")
                scan_date = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
                captured_at = int(time.time())
                self.db.replace_daily_deals(scan_date, items, run_id, captured_at)
                finished_at = int(time.time())
                self.db.finish_deal_run(
                    run_id,
                    finished_at,
                    len(items),
                    len(items),
                    good_count,
                    needed_count,
                    cautious_count,
                    scan_date=scan_date,
                )
                self.next_deals_at = next_daily_deal_ts(
                    finished_at, self.settings.deals_hour, self.settings.deals_minute
                )
                logger.info(
                    "每日折扣扫描完成：%s 款（好价 %s / 按需 %s / 谨慎 %s）",
                    len(items),
                    good_count,
                    needed_count,
                    cautious_count,
                )
                github_result = await self.sync_deals_to_github()
                return {
                    "run_id": run_id,
                    "trigger": trigger,
                    "scan_date": scan_date,
                    "total": len(items),
                    "saved": len(items),
                    "counts": {
                        "all": len(items),
                        "good": good_count,
                        "needed": needed_count,
                        "cautious": cautious_count,
                    },
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "github_sync": github_result,
                }
            except asyncio.CancelledError:
                self.db.finish_deal_run(run_id, int(time.time()), 0, 0, 0, 0, 0, error="cancelled")
                raise
            except Exception as exc:
                message = exc.message if isinstance(exc, UpstreamError) else "折扣扫描失败，请稍后重试"
                logger.warning("折扣扫描失败：%s", exc)
                self.db.finish_deal_run(run_id, int(time.time()), 0, 0, 0, 0, 0, error=message)
                if isinstance(exc, UpstreamError):
                    raise
                raise UpstreamError(message) from exc

    def deals(self) -> Dict[str, Any]:
        latest = self.db.get_latest_deals()
        counts = {"all": 0, "good": 0, "needed": 0, "cautious": 0}
        items: List[Dict[str, Any]] = []
        if latest:
            items = latest["items"]
            for item in items:
                item["followed"] = False
            followed = self.db.list_following_ids()
            for item in items:
                item["followed"] = item["product_id"] in followed
                item["product_url"] = product_url(item["product_id"])
            counts["all"] = len(items)
            counts["good"] = sum(1 for item in items if item["tier"] == "good")
            counts["needed"] = sum(1 for item in items if item["tier"] == "needed")
            counts["cautious"] = sum(1 for item in items if item["tier"] == "cautious")
        last_run = self.db.get_last_deal_run()
        return {
            "scan_date": latest["scan_date"] if latest else None,
            "captured_at": latest["captured_at"] if latest else None,
            "total": len(items),
            "counts": counts,
            "items": items,
            "last_run": last_run,
            "interval": self.settings.deals_interval,
            "schedule": f"{self.settings.deals_hour:02d}:{self.settings.deals_minute:02d}",
            "next_scan_at": self.next_deals_at,
            "tiers": {
                "good": {"label": DEAL_TIER_LABELS["good"], "rule": "≤ 5折"},
                "needed": {"label": DEAL_TIER_LABELS["needed"], "rule": "5折～7折"},
                "cautious": {"label": DEAL_TIER_LABELS["cautious"], "rule": "> 7折"},
            },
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


async def deals_scheduler_loop(service: PriceService) -> None:
    """进程内定时器：每天北京时间固定时刻（默认 08:15）扫描官网折扣商品。"""
    logger.info(
        "每日折扣力度扫描任务已启动，每天 %02d:%02d（北京时间）执行",
        service.settings.deals_hour,
        service.settings.deals_minute,
    )
    startup_at = int(time.time())
    while True:
        try:
            now = int(time.time())
            now_dt = datetime.fromtimestamp(now, BEIJING_TZ)
            today = now_dt.strftime("%Y-%m-%d")
            scheduled_dt = now_dt.replace(
                hour=service.settings.deals_hour,
                minute=service.settings.deals_minute,
                second=0,
                microsecond=0,
            )
            scheduled_ts = int(scheduled_dt.timestamp())
            last_ok = service.db.get_last_deal_run(successful_only=True)
            last_any = service.db.get_last_deal_run()
            last_ok_date = last_ok.get("scan_date") if last_ok else None
            last_ok_finished = int(last_ok.get("finished_at") or 0) if last_ok else 0
            today_satisfied = (
                last_ok_date == today and last_ok_finished >= scheduled_ts
            )

            if (
                not today_satisfied
                and last_any
                and last_any.get("error")
                and last_any.get("finished_at")
            ):
                # 今天的扫描失败了：1 小时后重试，避免偶发网络问题导致今天没有数据。
                next_at = int(last_any["finished_at"]) + 3600
            elif today_satisfied:
                # 今天到点后已经成功扫描过：排到明天同一时刻。
                next_at = int((scheduled_dt + timedelta(days=1)).timestamp())
            else:
                # 今天还没扫描：到点执行；如果启动时已经过了今天的时刻，
                # 则在启动后 12 秒补扫（用固定 startup_at，避免反复重置等待）。
                next_at = max(scheduled_ts, startup_at + 12)
            service.next_deals_at = next_at
            delay = next_at - now
            if delay > 0:
                await asyncio.sleep(min(delay, 60))
                continue
            if service._deals_lock.locked():
                await asyncio.sleep(5)
                continue
            logger.info("开始每日折扣力度扫描")
            result = await service.scan_deals(trigger="auto")
            logger.info(
                "每日折扣力度扫描完成：共 %s 款（好价 %s / 按需 %s / 谨慎 %s）",
                result["total"],
                result["counts"]["good"],
                result["counts"]["needed"],
                result["counts"]["cautious"],
            )
        except asyncio.CancelledError:
            logger.info("每日折扣力度扫描任务已停止")
            raise
        except Exception:
            logger.exception("每日折扣力度扫描任务发生异常")
            service.next_deals_at = int(time.time()) + 3600
            await asyncio.sleep(60)
