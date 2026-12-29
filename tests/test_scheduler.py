from __future__ import annotations

import asyncio
from types import SimpleNamespace

import app.service as service_module


class FakeSchedulerService:
    def __init__(self, clock):
        self.clock = clock
        self.settings = SimpleNamespace(refresh_interval=21600)
        self._refresh_lock = SimpleNamespace(locked=lambda: False)
        self.next_refresh_at = None
        self.last_finished = None
        self.calls = []
        self.db = self

    def get_last_refresh(self):
        if self.last_finished is None:
            return None
        return {"finished_at": self.last_finished}

    async def refresh_watchlist(self, trigger="auto"):
        self.calls.append((trigger, self.clock["now"]))
        self.last_finished = int(self.clock["now"])
        return {"total": 0, "succeeded": 0, "failed": 0}


def test_scheduler_first_run_fires_without_previous_refresh(monkeypatch):
    """全新数据库（没有历史刷新记录）时，首次自动刷新也必须真正触发。"""
    clock = {"now": 1000.0}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        # 推进虚拟时钟并让出事件循环，永远不真正等待。
        clock["now"] += float(seconds)
        await real_sleep(0)

    monkeypatch.setattr(service_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        fake = FakeSchedulerService(clock)
        task = asyncio.create_task(service_module.scheduler_loop(fake))
        for _ in range(200):
            if fake.calls:
                break
            await real_sleep(0)
        assert fake.calls, "首次自动刷新没有触发"
        assert fake.calls[0] == ("auto", 1008.0)
        # 首次刷新写入记录后，下一次应按刷新间隔排期。
        for _ in range(20):
            await real_sleep(0)
        assert fake.next_refresh_at == 1008 + 21600
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())


class FakeDealsSchedulerService:
    def __init__(self, clock):
        self.clock = clock
        self.settings = SimpleNamespace(deals_interval=86400)
        self._deals_lock = SimpleNamespace(locked=lambda: False)
        self.next_deals_at = None
        self.last_finished = None
        self.calls = []
        self.db = self

    def get_last_deal_run(self):
        if self.last_finished is None:
            return None
        return {"finished_at": self.last_finished, "error": None}

    async def scan_deals(self, trigger="auto"):
        self.calls.append((trigger, self.clock["now"]))
        self.last_finished = int(self.clock["now"])
        return {"total": 3, "counts": {"good": 1, "needed": 1, "cautious": 1}}


def test_deals_scheduler_first_run_fires_and_schedules_next_day(monkeypatch):
    clock = {"now": 2000.0}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        clock["now"] += float(seconds)
        await real_sleep(0)

    monkeypatch.setattr(service_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        fake = FakeDealsSchedulerService(clock)
        task = asyncio.create_task(service_module.deals_scheduler_loop(fake))
        for _ in range(200):
            if fake.calls:
                break
            await real_sleep(0)
        assert fake.calls, "每日折扣首次扫描没有触发"
        assert fake.calls[0] == ("auto", 2012.0)
        for _ in range(20):
            await real_sleep(0)
        assert fake.next_deals_at == 2012 + 86400
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())
