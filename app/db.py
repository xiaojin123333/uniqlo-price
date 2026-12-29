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

CREATE INDEX IF NOT EXISTS idx_snapshots_product_time
    ON snapshots(product_id, captured_at, id);
CREATE INDEX IF NOT EXISTS idx_products_following
    ON products(following, followed_at);
CREATE INDEX IF NOT EXISTS idx_refresh_runs_finished
    ON refresh_runs(finished_at);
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
        """仅在价格、促销标签或尺码有货情况变化时新增记录，避免重复数据。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            last = conn.execute(
                """
                SELECT price, origin_price, label, available_skus, total_skus, in_stock
                FROM snapshots WHERE product_id = ?
                ORDER BY captured_at DESC, id DESC LIMIT 1
                """,
                (product_id,),
            ).fetchone()
            changed = last is None
            if last is not None:
                changed = any(
                    (
                        float(last["price"]) != float(snap["price"]),
                        float(last["origin_price"] or 0) != float(snap.get("origin_price") or 0),
                        (last["label"] or "") != (snap.get("label") or ""),
                        last["available_skus"] != snap.get("available_skus"),
                        last["total_skus"] != snap.get("total_skus"),
                        int(last["in_stock"] or 0) != (1 if snap.get("in_stock") else 0),
                    )
                )
            if changed:
                conn.execute(
                    """
                    INSERT INTO snapshots (
                        product_id, captured_at, price, origin_price, label, status_label,
                        available_skus, total_skus, stock_total, in_stock
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    ),
                )
            conn.commit()
            return changed
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_snapshots(self, product_id: str, limit: int = 2000) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT id, product_id, captured_at, price, origin_price, label, status_label,
                           available_skus, total_skus, stock_total, in_stock
                    FROM snapshots WHERE product_id = ?
                    ORDER BY captured_at DESC, id DESC LIMIT ?
                ) ORDER BY captured_at ASC, id ASC
                """,
                (product_id, limit),
            ).fetchall()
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

    def get_last_refresh(self) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM refresh_runs
                WHERE finished_at IS NOT NULL
                ORDER BY finished_at DESC, id DESC LIMIT 1
                """
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()
