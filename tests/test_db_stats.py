from __future__ import annotations

import json

from app.db import Database
from app.service import compute_price_stats
from tests.helpers import detail_payload


def test_empty_stats_shape():
    stats = compute_price_stats([])
    assert stats["trend"] == "new"
    assert stats["lowest_price"] is None
    assert stats["snapshot_count"] == 0


def test_snapshot_deduplication_and_price_stats(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    payload = detail_payload()
    product = payload["product"]
    pid = product["product_id"]
    db.upsert_product(product, json.dumps(payload, ensure_ascii=False), 1000)

    base = {
        "price": 399,
        "origin_price": 399,
        "label": "",
        "status_label": "",
        "available_skus": 21,
        "total_skus": 21,
        "stock_total": 400,
        "in_stock": True,
    }
    assert db.record_snapshot_if_changed(pid, base, 1000) is True
    # 价格、促销、尺码可用性都没变化：不重复写入。
    assert db.record_snapshot_if_changed(pid, dict(base), 1100) is False

    cheaper = dict(base, price=299.0, label="concessional_rate", status_label="超值精选")
    assert db.record_snapshot_if_changed(pid, cheaper, 2000) is True

    lowest = dict(base, price=249.0, label="time_doptimal", status_label="限时特优")
    assert db.record_snapshot_if_changed(pid, lowest, 3000) is True

    # 价格不变，但少了一个有货尺码：需要留痕用于价位/库存变化记录。
    fewer_sizes = dict(lowest, available_skus=20)
    assert db.record_snapshot_if_changed(pid, fewer_sizes, 4000) is True
    assert db.record_snapshot_if_changed(pid, dict(fewer_sizes), 5000) is False

    history = db.get_snapshots(pid)
    assert [item["captured_at"] for item in history] == [1000, 2000, 3000, 4000]
    assert [item["price"] for item in history] == [399, 299.0, 249.0, 249.0]
    assert history[-1]["available_skus"] == 20

    stats = compute_price_stats(history)
    assert stats["first_price"] == 399
    assert stats["last_price"] == 249.0
    assert stats["previous_price"] == 299.0
    assert stats["lowest_price"] == 249
    assert stats["highest_price"] == 399
    assert stats["price_change"] == -50
    assert stats["trend"] == "down"
    assert stats["at_lowest"] is True
    assert stats["snapshot_count"] == 4
    assert stats["tracking_since"] == 1000
    assert stats["last_record_at"] == 4000
    # 最近一次价格变化发生在 3000；4000 只是尺码库存变化。
    assert stats["price_changed_at"] == 3000
    assert stats["lowest_at"] == 3000
    assert db.count_snapshots() == 4


def test_follow_state_and_followed_at(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    payload = detail_payload()
    product = payload["product"]
    pid = product["product_id"]
    db.upsert_product(product, json.dumps(payload, ensure_ascii=False), 1000)

    assert db.list_following_ids() == set()
    assert db.set_following(pid, True, 1111) is True
    row = db.get_product(pid)
    assert row["following"] == 1
    assert row["followed_at"] == 1111
    assert db.list_following_ids() == {pid}
    # 重复关注不应改写最初关注时间。
    db.set_following(pid, True, 2222)
    assert db.get_product(pid)["followed_at"] == 1111
    snap = {
        "price": product["price"],
        "origin_price": product["origin_price"],
        "label": product["label"],
        "status_label": product["status_label"],
        "available_skus": 20,
        "total_skus": 21,
        "stock_total": 300,
        "in_stock": True,
    }
    assert db.record_snapshot_if_changed(pid, snap, 2500) is True

    assert len(db.list_following()) == 1
    db.set_following(pid, False, 3333)
    row = db.get_product(pid)
    assert row["following"] == 0
    assert row["followed_at"] is None
    assert db.list_following() == []
    # 取消关注不清空价位记录。
    assert len(db.get_snapshots(pid)) == 1
    assert db.set_following("missing", True, 1) is False


def test_refresh_run_bookkeeping(tmp_path):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    assert db.get_last_refresh() is None
    run_id = db.create_refresh_run("manual", 100, 3)
    db.finish_refresh_run(run_id, 120, 2, 1, "487517: 超时")
    last = db.get_last_refresh()
    assert last["id"] == run_id
    assert last["trigger"] == "manual"
    assert last["total"] == 3
    assert last["succeeded"] == 2
    assert last["failed"] == 1
    assert last["error"] == "487517: 超时"
    db.create_refresh_run("auto", 130, 0)  # 尚未完成的不应被当作最近一次刷新
    assert db.get_last_refresh()["id"] == run_id
