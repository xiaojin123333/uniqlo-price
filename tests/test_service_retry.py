from __future__ import annotations

import asyncio

import app.service as service_module
from app.config import BASE_DIR, Settings
from app.db import Database
from app.service import PriceService, next_refresh_slot_after
from app.uniqlo import UpstreamError
from tests.helpers import detail_payload

P1 = "u0000000074907"
P2 = "u0000000074852"


class FlakyUpstream:
    def __init__(self):
        self.failing = set()
        self.calls = []

    async def fetch_product(self, product_id):
        self.calls.append(product_id)
        if product_id in self.failing:
            raise UpstreamError("官网暂时不可达（模拟）")
        return detail_payload(product_id)


def make_service(tmp_path, monkeypatch, start=10000):
    clock = {"now": float(start)}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    settings = Settings(
        base_dir=BASE_DIR,
        data_dir=tmp_path / "data",
        scheduler_enabled=False,
        retry_delay=900,
    )
    db = Database(settings.db_path)
    db.init_schema()
    upstream = FlakyUpstream()
    return PriceService(settings, db, upstream), upstream, clock


def test_failed_watchlist_item_retries_once_after_delay(tmp_path, monkeypatch):
    service, upstream, clock = make_service(tmp_path, monkeypatch)

    async def scenario():
        await service.follow(P1)
        await service.follow(P2)
        upstream.failing = {P2}
        upstream.calls.clear()
        clock["now"] = 20000.0
        first = await service.refresh_watchlist(trigger="auto")
        assert first["total"] == 2
        assert first["succeeded"] == 1
        assert first["failed"] == 1
        assert first["retry_scheduled"] == 1
        assert set(upstream.calls) == {P1, P2}
        assert service.next_retry_at == 20900
        assert service.status()["pending_retries"] == 1
        assert service.status()["next_retry_at"] == 20900
        # 跟随固定档期而不是从完成时间累加。
        assert service.next_refresh_at == next_refresh_slot_after(20000, service.settings.refresh_slots)

        # 模拟进程重启：待重试队列落在数据库里，新实例仍知道要重试谁。
        restarted = PriceService(service.settings, service.db, upstream)
        assert restarted.next_retry_at == 20900
        assert restarted.status()["pending_retries"] == 1

        # 还没到 15 分钟：重试任务不执行，也不清掉待重试项。
        upstream.failing = set()
        upstream.calls.clear()
        early = await restarted.refresh_watchlist(trigger="retry")
        assert early["total"] == 0
        assert upstream.calls == []
        assert restarted.next_retry_at == 20900

        # 到期后只重试上次失败的那一件。
        clock["now"] = 20901.0
        retried = await restarted.refresh_watchlist(trigger="retry")
        assert retried["trigger"] == "retry"
        assert retried["total"] == 1
        assert retried["succeeded"] == 1
        assert retried["failed"] == 0
        assert upstream.calls == [P2]
        assert restarted.next_retry_at is None
        assert restarted.status()["pending_retries"] == 0

    asyncio.run(scenario())


def test_retry_failure_is_not_requeued_forever(tmp_path, monkeypatch):
    service, upstream, clock = make_service(tmp_path, monkeypatch)

    async def scenario():
        await service.follow(P1)
        await service.follow(P2)
        upstream.failing = {P2}
        clock["now"] = 30000.0
        first = await service.refresh_watchlist(trigger="auto")
        assert first["failed"] == 1 and service.next_retry_at == 30900

        # 到期重试仍然失败：只自动重试这一次，之后等下一个固定档期。
        clock["now"] = 30901.0
        retried = await service.refresh_watchlist(trigger="retry")
        assert retried["total"] == 1
        assert retried["failed"] == 1
        assert service.next_retry_at is None
        assert service.status()["pending_retries"] == 0
        again = await service.refresh_watchlist(trigger="retry")
        assert again["total"] == 0

    asyncio.run(scenario())
