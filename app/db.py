"""SQLite 数据访问层：商品、价格快照、关注状态与刷新记录。"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    code TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT '',
    gender_group TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL DEFAULT 0,
    max_price REAL,
    origin_price REAL,
    discount REAL,
    label TEXT NOT NULL DEFAULT '',
    status_label TEXT NOT NULL DEFAULT '',
    promo_begin INTEGER,
    promo_end INTEGER,
    is_new INTEGER NOT NULL DEFAULT 0,
    tags TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    product_url TEXT NOT NULL DEFAULT '',
    following INTEGER NOT NULL DEFAULT 0,
    followed_at INTEGER,
    first_seen_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    detail_json TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    captured_at INTEGER NOT NULL,
    price REAL NOT NULL,
    origin_price REAL,
    label TEXT NOT NULL DEFAULT '',
    status_label TEXT NOT NULL DEFAULT '',
    available_skus INTEGER,
    total_skus INTEGER,
    stock_total INTEGER,
    in_stock INTEGER NOT NULL DEFAULT 0,
    promo_begin INTEGER,
    promo_end INTEGER,
    changed_fields TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS refresh_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger TEXT NOT NULL DEFAULT 'manual',
    started_at INTEGER NOT NULL,
    finished_at INTEGER,
    total INTEGER NOT NULL DEFAULT 0,
    succeeded INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

-- 关注商品刷新失败后的待重试队列（落库，服务重启也不丢）。
CREATE TABLE IF NOT EXISTS refresh_retries (
    product_id TEXT PRIMARY KEY,
    due_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS deal_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger TEXT NOT NULL DEFAULT 'auto',
    started_at INTEGER NOT NULL,
    finished_at INTEGER,
    scan_date TEXT,
    total INTEGER NOT NULL DEFAULT 0,
    saved INTEGER NOT NULL DEFAULT 0,
    good_count INTEGER NOT NULL DEFAULT 0,
    needed_count INTEGER NOT NULL DEFAULT 0,
    cautious_count INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

CREATE TABLE IF NOT EXISTS daily_deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_date TEXT NOT NULL,
    run_id INTEGER NOT NULL,
    product_id TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL,
    origin_price REAL NOT NULL,
    discount REAL NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    status_label TEXT NOT NULL DEFAULT '',
    tier TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    product_url TEXT NOT NULL DEFAULT '',
    promo_begin INTEGER,
    promo_end INTEGER,
    captured_at INTEGER NOT NULL,
    UNIQUE (scan_date, product_id)
);

-- 每次扫描的完整明细（追加保留）；daily_deals 只保存每天最新一次，供页面和按日归档使用。
CREATE TABLE IF NOT EXISTS deal_run_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    scan_date TEXT NOT NULL,
    product_id TEXT NOT NULL,
    code TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    full_name TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT '',
    season TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL,
    origin_price REAL NOT NULL,
    discount REAL NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    status_label TEXT NOT NULL DEFAULT '',
    tier TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    image_url TEXT NOT NULL DEFAULT '',
    product_url TEXT NOT NULL DEFAULT '',
    promo_begin INTEGER,
    promo_end INTEGER,
    captured_at INTEGER NOT NULL,
    gender_group TEXT NOT NULL DEFAULT '',
    UNIQUE (run_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_product_time
    ON snapshots(product_id, captured_at, id);
CREATE INDEX IF NOT EXISTS idx_products_following
    ON products(following, followed_at);
CREATE INDEX IF NOT EXISTS idx_refresh_runs_finished
    ON refresh_runs(finished_at);
CREATE INDEX IF NOT EXISTS idx_deal_runs_finished
    ON deal_runs(finished_at);
CREATE INDEX IF NOT EXISTS idx_daily_deals_scan
    ON daily_deals(scan_date, tier, discount);
CREATE INDEX IF NOT EXISTS idx_deal_run_items_run
    ON deal_run_items(run_id, tier, discount);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.executescript(SCHEMA)
            # 兼容旧版本数据库：给已存在的 daily_deals 表补充后来新增的字段。
            existing = {
                row["name"] for row in conn.execute("PRAGMA table_info(daily_deals)").fetchall()
            }
            if "gender_group" not in existing:
                conn.execute("ALTER TABLE daily_deals ADD COLUMN gender_group TEXT NOT NULL DEFAULT ''")
            if "category" not in existing:
                conn.execute("ALTER TABLE daily_deals ADD COLUMN category TEXT NOT NULL DEFAULT ''")
            if "promo_begin" not in existing:
                conn.execute("ALTER TABLE daily_deals ADD COLUMN promo_begin INTEGER")
            snapshot_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(snapshots)").fetchall()
            }
            if "promo_begin" not in snapshot_columns:
                conn.execute("ALTER TABLE snapshots ADD COLUMN promo_begin INTEGER")
            if "promo_end" not in snapshot_columns:
                conn.execute("ALTER TABLE snapshots ADD COLUMN promo_end INTEGER")
            if "changed_fields" not in snapshot_columns:
                conn.execute("ALTER TABLE snapshots ADD COLUMN changed_fields TEXT NOT NULL DEFAULT ''")
            # 旧库升级：把每天最新一份快照补进按次保留表；已被旧版本覆盖的更早扫描无法恢复。
            has_run_items = conn.execute("SELECT COUNT(*) AS n FROM deal_run_items").fetchone()["n"]
            if not has_run_items:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO deal_run_items (
                        run_id, scan_date, product_id, code, name, full_name, gender, gender_group,
                        season, price, origin_price, discount, label, status_label, tier, category,
                        image_url, product_url, promo_begin, promo_end, captured_at
                    )
                    SELECT run_id, scan_date, product_id, code, name, full_name, gender, gender_group,
                           season, price, origin_price, discount, label, status_label, tier, category,
                           image_url, product_url, promo_begin, promo_end, captured_at
                    FROM daily_deals
                    """
                )
            conn.commit()
        finally:
            conn.close()

    def upsert_product(self, product: Dict[str, Any], detail_json: str, now: int) -> None:
        """写入商品最新资料，不改变已有的关注状态和历史首见时间。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            exists = conn.execute(
                "SELECT 1 FROM products WHERE product_id = ?", (product["product_id"],)
            ).fetchone()
            values = (
                product.get("code", ""),
                product.get("name", ""),
                product.get("full_name", ""),
                product.get("gender", ""),
                product.get("season", ""),
                product.get("price", 0),
                product.get("max_price"),
                product.get("origin_price"),
                product.get("discount"),
                product.get("label", ""),
                product.get("status_label", ""),
                product.get("promo_begin"),
                product.get("promo_end"),
                1 if product.get("is_new") else 0,
                product.get("tags", ""),
                product.get("image_url", ""),
                product.get("product_url", ""),
                now,
                detail_json,
                product["product_id"],
            )
            if exists:
                conn.execute(
                    """
                    UPDATE products SET
                        code = ?, name = ?, full_name = ?, gender = ?, season = ?,
                        price = ?, max_price = ?, origin_price = ?, discount = ?,
                        label = ?, status_label = ?, promo_begin = ?, promo_end = ?,
                        is_new = ?, tags = ?, image_url = ?, product_url = ?,
                        updated_at = ?, detail_json = ?
                    WHERE product_id = ?
                    """,
                    values,
                )
            else:
                conn.execute(
                    """
                    INSERT INTO products (
                        code, name, full_name, gender, season,
                        price, max_price, origin_price, discount,
                        label, status_label, promo_begin, promo_end,
                        is_new, tags, image_url, product_url,
                        updated_at, detail_json, product_id,
                        following, followed_at, first_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?)
                    """,
                    values + (now,),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def set_following(self, product_id: str, following: bool, now: int) -> bool:
        conn = self._connect()
        try:
            if following:
                cursor = conn.execute(
                    """
                    UPDATE products
                    SET following = 1,
                        followed_at = CASE WHEN following = 1 AND followed_at IS NOT NULL
                                           THEN followed_at ELSE ? END
                    WHERE product_id = ?
                    """,
                    (now, product_id),
                )
            else:
                cursor = conn.execute(
                    "UPDATE products SET following = 0, followed_at = NULL WHERE product_id = ?",
                    (product_id,),
                )
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()

    def get_product(self, product_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def list_following(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM products
                WHERE following = 1
                ORDER BY followed_at DESC, updated_at DESC
                """
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def list_following_ids(self) -> Set[str]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT product_id FROM products WHERE following = 1").fetchall()
            return {row["product_id"] for row in rows}
        finally:
            conn.close()

    def record_snapshot_if_changed(self, product_id: str, snap: Dict[str, Any], captured_at: int) -> bool:
        """仅在价格、促销信息或尺码有货情况变化时新增记录，并标明变化字段。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            last = conn.execute(
                """
                SELECT price, origin_price, label, promo_begin, promo_end,
                       available_skus, total_skus, in_stock
                FROM snapshots WHERE product_id = ?
                ORDER BY captured_at DESC, id DESC LIMIT 1
                """,
                (product_id,),
            ).fetchone()
            changed_fields: List[str] = []
            if last is None:
                changed_fields.append("init")
            else:
                if float(last["price"]) != float(snap["price"]):
                    changed_fields.append("price")
                if float(last["origin_price"] or 0) != float(snap.get("origin_price") or 0):
                    changed_fields.append("origin_price")
                if (last["label"] or "") != (snap.get("label") or ""):
                    changed_fields.append("label")
                old_begin = last["promo_begin"] if last["promo_begin"] is not None else None
                new_begin = snap.get("promo_begin") if snap.get("promo_begin") is not None else None
                if old_begin != new_begin:
                    changed_fields.append("promo_begin")
                old_end = last["promo_end"] if last["promo_end"] is not None else None
                new_end = snap.get("promo_end") if snap.get("promo_end") is not None else None
                if old_end != new_end:
                    changed_fields.append("promo_end")
                if (
                    last["available_skus"] != snap.get("available_skus")
                    or last["total_skus"] != snap.get("total_skus")
                    or int(last["in_stock"] or 0) != (1 if snap.get("in_stock") else 0)
                ):
                    changed_fields.append("stock")
            changed = bool(changed_fields)
            if changed:
                conn.execute(
                    """
                    INSERT INTO snapshots (
                        product_id, captured_at, price, origin_price, label, status_label,
                        available_skus, total_skus, stock_total, in_stock,
                        promo_begin, promo_end, changed_fields
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        product_id,
                        captured_at,
                        snap["price"],
                        snap.get("origin_price"),
                        snap.get("label") or "",
                        snap.get("status_label") or "",
                        snap.get("available_skus"),
                        snap.get("total_skus"),
                        snap.get("stock_total"),
                        1 if snap.get("in_stock") else 0,
                        snap.get("promo_begin"),
                        snap.get("promo_end"),
                        ",".join(changed_fields),
                    ),
                )
            conn.commit()
            return changed
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_snapshots(self, product_id: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            sql = """
                SELECT id, product_id, captured_at, price, origin_price, label, status_label,
                       available_skus, total_skus, stock_total, in_stock,
                       promo_begin, promo_end, changed_fields
                FROM snapshots WHERE product_id = ?
                ORDER BY captured_at ASC, id ASC
            """
            params: tuple = (product_id,)
            if limit is not None and int(limit) > 0:
                # 仍支持调用方显式只要最近 N 条，但默认返回完整历史，不再静默截断。
                sql = "SELECT * FROM (" + sql.replace(" ORDER BY captured_at ASC, id ASC", " ORDER BY captured_at DESC, id DESC LIMIT ?") + ") ORDER BY captured_at ASC, id ASC"
                params = (product_id, int(limit))
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def count_snapshots(self) -> int:
        conn = self._connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS n FROM snapshots").fetchone()
            return int(row["n"]) if row else 0
        finally:
            conn.close()

    def create_refresh_run(self, trigger: str, started_at: int, total: int) -> int:
        conn = self._connect()
        try:
            cursor = conn.execute(
                "INSERT INTO refresh_runs (trigger, started_at, total) VALUES (?, ?, ?)",
                (trigger, started_at, total),
            )
            conn.commit()
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def finish_refresh_run(
        self,
        run_id: int,
        finished_at: int,
        succeeded: int,
        failed: int,
        error: Optional[str] = None,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                UPDATE refresh_runs
                SET finished_at = ?, succeeded = ?, failed = ?, error = ?
                WHERE id = ?
                """,
                (finished_at, succeeded, failed, error, run_id),
            )
            conn.commit()
        finally:
            conn.close()

    def get_last_refresh(self, trigger: Optional[str] = None) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            sql = "SELECT * FROM refresh_runs WHERE finished_at IS NOT NULL"
            params: tuple = ()
            if trigger:
                sql += " AND trigger = ?"
                params = (trigger,)
            sql += " ORDER BY finished_at DESC, id DESC LIMIT 1"
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def set_refresh_retry(self, product_id: str, due_at: int) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO refresh_retries (product_id, due_at) VALUES (?, ?)
                ON CONFLICT(product_id) DO UPDATE SET due_at = excluded.due_at
                """,
                (product_id, int(due_at)),
            )
            conn.commit()
        finally:
            conn.close()

    def clear_refresh_retry(self, product_id: str) -> None:
        conn = self._connect()
        try:
            conn.execute("DELETE FROM refresh_retries WHERE product_id = ?", (product_id,))
            conn.commit()
        finally:
            conn.close()

    def list_refresh_retries(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT product_id, due_at FROM refresh_retries ORDER BY due_at ASC, product_id ASC"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def count_refresh_retries(self) -> int:
        conn = self._connect()
        try:
            row = conn.execute("SELECT COUNT(*) AS n FROM refresh_retries").fetchone()
            return int(row["n"]) if row else 0
        finally:
            conn.close()

    # ---------- 每日全站折扣力度扫描 ----------
    def create_deal_run(self, trigger: str, started_at: int) -> int:
        conn = self._connect()
        try:
            cursor = conn.execute(
                "INSERT INTO deal_runs (trigger, started_at) VALUES (?, ?)",
                (trigger, started_at),
            )
            conn.commit()
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def finish_deal_run(
        self,
        run_id: int,
        finished_at: int,
        total: int,
        saved: int,
        good_count: int,
        needed_count: int,
        cautious_count: int,
        scan_date: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                UPDATE deal_runs
                SET finished_at = ?, scan_date = ?, total = ?, saved = ?,
                    good_count = ?, needed_count = ?, cautious_count = ?, error = ?
                WHERE id = ?
                """,
                (
                    finished_at,
                    scan_date,
                    total,
                    saved,
                    good_count,
                    needed_count,
                    cautious_count,
                    error,
                    run_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def replace_daily_deals(
        self,
        scan_date: str,
        items: List[Dict[str, Any]],
        run_id: int,
        captured_at: int,
    ) -> None:
        """保存本次扫描的完整明细，并更新当天的最新快照。

        deal_run_items 按 run_id 追加保留每一次扫描；daily_deals 仍只保留每天最后一次，
        兼容页面查询和按日导出的既有语义。
        """
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            rows = [
                (
                    run_id,
                    scan_date,
                    item.get("product_id", ""),
                    item.get("code", ""),
                    item.get("name", ""),
                    item.get("full_name", ""),
                    item.get("gender", ""),
                    item.get("gender_group", ""),
                    item.get("season", ""),
                    item.get("price", 0),
                    item.get("origin_price", 0),
                    item.get("discount", 0),
                    item.get("label", ""),
                    item.get("status_label", ""),
                    item.get("tier", "cautious"),
                    item.get("category", "其他"),
                    item.get("image_url", ""),
                    item.get("product_url", ""),
                    item.get("promo_begin"),
                    item.get("promo_end"),
                    captured_at,
                )
                for item in items
            ]
            conn.execute("DELETE FROM deal_run_items WHERE run_id = ?", (run_id,))
            conn.executemany(
                """
                INSERT INTO deal_run_items (
                    run_id, scan_date, product_id, code, name, full_name, gender, gender_group, season,
                    price, origin_price, discount, label, status_label, tier, category,
                    image_url, product_url, promo_begin, promo_end, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.execute("DELETE FROM daily_deals WHERE scan_date = ?", (scan_date,))
            conn.executemany(
                """
                INSERT INTO daily_deals (
                    run_id, scan_date, product_id, code, name, full_name, gender, gender_group, season,
                    price, origin_price, discount, label, status_label, tier, category,
                    image_url, product_url, promo_begin, promo_end, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_last_deal_run(self, successful_only: bool = False) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            sql = "SELECT * FROM deal_runs WHERE finished_at IS NOT NULL"
            if successful_only:
                sql += " AND error IS NULL AND scan_date IS NOT NULL"
            sql += " ORDER BY finished_at DESC, id DESC LIMIT 1"
            row = conn.execute(sql).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def list_deal_runs(self, limit: int = 100, successful_only: bool = True) -> List[Dict[str, Any]]:
        """按时间倒序返回扫描批次记录。"""
        conn = self._connect()
        try:
            sql = "SELECT * FROM deal_runs WHERE finished_at IS NOT NULL"
            if successful_only:
                sql += " AND error IS NULL AND scan_date IS NOT NULL"
            sql += " ORDER BY id DESC LIMIT ?"
            rows = conn.execute(sql, (max(1, min(int(limit), 1000)),)).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_latest_deals(self) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            latest = conn.execute("SELECT MAX(scan_date) AS d FROM daily_deals").fetchone()
            scan_date = latest["d"] if latest else None
            if not scan_date:
                return None
            return self._deals_for_date(conn, scan_date)
        finally:
            conn.close()

    def _deals_for_date(self, conn: sqlite3.Connection, scan_date: str) -> Dict[str, Any]:
        rows = conn.execute(
            """
            SELECT scan_date, product_id, code, name, full_name, gender, gender_group, season,
                   price, origin_price, discount, label, status_label, tier, category,
                   image_url, product_url, promo_begin, promo_end, captured_at
            FROM daily_deals
            WHERE scan_date = ?
            ORDER BY
                CASE tier WHEN 'good' THEN 0 WHEN 'needed' THEN 1 ELSE 2 END,
                discount ASC, price ASC, code ASC
            """,
            (scan_date,),
        ).fetchall()
        items = [dict(row) for row in rows]
        captured_at = max((int(item["captured_at"] or 0) for item in items), default=0)
        return {"scan_date": scan_date, "captured_at": captured_at or None, "items": items}

    def get_deal_run_items(self, run_id: int) -> Optional[Dict[str, Any]]:
        """读取某一次扫描保留的完整商品明细。"""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT run_id, scan_date, product_id, code, name, full_name, gender, gender_group,
                       season, price, origin_price, discount, label, status_label, tier, category,
                       image_url, product_url, promo_begin, promo_end, captured_at
                FROM deal_run_items
                WHERE run_id = ?
                ORDER BY
                    CASE tier WHEN 'good' THEN 0 WHEN 'needed' THEN 1 ELSE 2 END,
                    discount ASC, price ASC, code ASC
                """,
                (int(run_id),),
            ).fetchall()
            items = [dict(row) for row in rows]
            if not items:
                return None
            captured_at = max((int(item["captured_at"] or 0) for item in items), default=0)
            return {
                "run_id": int(run_id),
                "scan_date": items[0].get("scan_date"),
                "captured_at": captured_at or None,
                "items": items,
            }
        finally:
            conn.close()

    def get_deal_dates(self) -> List[str]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT DISTINCT scan_date FROM daily_deals ORDER BY scan_date ASC"
            ).fetchall()
            return [str(row["scan_date"]) for row in rows]
        finally:
            conn.close()

    def get_deals_for_date(self, scan_date: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            data = self._deals_for_date(conn, scan_date)
            if not data["items"]:
                return None
            return data
        finally:
            conn.close()
