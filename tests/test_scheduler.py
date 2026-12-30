from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import app.service as service_module
from app.config import DEFAULT_DEALS_EXTRA_SLOTS, DEFAULT_REFRESH_SLOTS

BEIJING = timezone(timedelta(hours=8))


def bj(year: int, month: int, day: int, hour: int, minute: int, second: int = 0) -> int:
    return int(datetime(year, month, day, hour, minute, second, tzinfo=BEIJING).timestamp())


def test_refresh_slot_helpers_are_fixed_beijing_times():
    slots = DEFAULT_REFRESH_SLOTS
    assert slots == ("00:05", "04:05", "08:05", "12:05", "16:05", "20:05")
    # 刚好在档期上：最近档期是此刻，下一次是 12:05。
    now = bj(2026, 12, 30, 8, 5, 0)
    assert service_module.latest_refresh_slot_at_or_before(now, slots) == now
    assert service_module.next_refresh_slot_after(now, slots) == bj(2026, 12, 30, 12, 5, 0)
    # 档期刚过一秒：仍然落在 08:05，下一次还是 12:05，不会因为完成时间漂移。
    now = bj(2026, 12, 30, 8, 5, 1)
    assert service_module.latest_refresh_slot_at_or_before(now, slots) == bj(2026, 12, 30, 8, 5, 0)
    assert service_module.next_refresh_slot_after(now, slots) == bj(2026, 12, 30, 12, 5, 0)
    # 零点后还没到 00:05：最近档期是昨天的 20:05，下一次是今天 00:05。
    now = bj(2026, 12, 31, 0, 1, 0)
    assert service_module.latest_refresh_slot_at_or_before(now, slots) == bj(2026, 12, 30, 20, 5, 0)
    assert service_module.next_refresh_slot_after(now, slots) == bj(2026, 12, 31, 0, 5, 0)


def test_deal_targets_include_friday_extra_scan():
    settings = SimpleNamespace(
        deals_hour=8,
        deals_minute=15,
        deals_extra_slots=DEFAULT_DEALS_EXTRA_SLOTS,
    )
    # 2026-12-25 是周五：08:20 已过 08:15，下一个档期是当天 08:45 的追加复核。
    friday_0820 = bj(2026, 12, 25, 8, 20, 0)
    assert service_module.latest_deal_target_at_or_before(friday_0820, settings) == bj(2026, 12, 25, 8, 15, 0)
    assert service_module.next_deal_target_after(friday_0820, settings) == bj(2026, 12, 25, 8, 45, 0)
    # 周五 08:45 之后：下一个是周六 08:15。
    friday_0850 = bj(2026, 12, 25, 8, 50, 0)
    assert service_module.next_deal_target_after(friday_0850, settings) == bj(2026, 12, 26, 8, 15, 0)
    # 周四已过 08:15：下一个是周五 08:15，而不是立刻插入 08:45。
    thursday_0900 = bj(2026, 12, 24, 9, 0, 0)
    assert service_module.next_deal_target_after(thursday_0900, settings) == bj(2026, 12, 25, 8, 15, 0)


class FakeSchedulerService:
    def __init__(self, clock):
        self.clock = clock
        self.settings = SimpleNamespace(
            refresh_interval=14400,
            refresh_slots=DEFAULT_REFRESH_SLOTS,
            retry_delay=900,
        )
        self._refresh_lock = SimpleNamespace(locked=lambda: False)
        self.next_refresh_at = None
        self.last_auto = None
        self.next_retry_at = None
        self.calls = []
        self.db = self

    def get_last_refresh(self, trigger=None):
        if trigger == "auto":
            return self.last_auto
        return self.last_auto

    async def refresh_watchlist(self, trigger="auto"):
        self.calls.append((trigger, int(self.clock["now"])))
        now = int(self.clock["now"])
        if trigger == "auto":
            self.last_auto = {"started_at": now, "finished_at": now, "trigger": "auto"}
            # 模拟一件商品失败：15 分钟后应有一次单独的重试，而不是等下一个 4 小时档期。
            self.next_retry_at = now + self.settings.retry_delay
        else:
            self.next_retry_at = None
        return {"total": 1, "succeeded": 1, "failed": 0}


def test_scheduler_runs_at_fixed_slot_and_then_retries_failed_item(monkeypatch):
    # 2026-12-30 周三 08:06:00，已经过了 08:05 档期，且没有历史自动刷新记录。
    clock = {"now": float(bj(2026, 12, 30, 8, 6, 0))}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        clock["now"] += float(seconds)
        await real_sleep(0)

    monkeypatch.setattr(service_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        fake = FakeSchedulerService(clock)
        task = asyncio.create_task(service_module.scheduler_loop(fake))
        for _ in range(200):
            if len(fake.calls) >= 1:
                break
            await real_sleep(0)
        assert fake.calls, "启动后的补跑没有触发"
        # 启动后 8 秒补跑，而不是每次循环重置 now+8。
        assert fake.calls[0] == ("auto", bj(2026, 12, 30, 8, 6, 8))
        for _ in range(50):
            if len(fake.calls) >= 2:
                break
            await real_sleep(0)
        # 第一次 08:06:08 完成后 15 分钟重试失败商品。
        assert fake.calls[1] == ("retry", bj(2026, 12, 30, 8, 21, 8))
        # 重试后没有待重试商品：下一轮回到固定档期 12:05，不再沿用完成时间累加。
        for _ in range(50):
            await real_sleep(0)
        assert fake.next_refresh_at == bj(2026, 12, 30, 12, 5, 0)
        assert len(fake.calls) == 2
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())


class FakeDealsSchedulerService:
    def __init__(self, clock, extra_slots):
        self.clock = clock
        self.settings = SimpleNamespace(
            deals_interval=86400,
            deals_hour=8,
            deals_minute=15,
            deals_extra_slots=extra_slots,
        )
        self._deals_lock = SimpleNamespace(locked=lambda: False)
        self.next_deals_at = None
        self.last_run = None
        self.calls = []
        self.db = self

    def get_last_deal_run(self, successful_only=False):
        if self.last_run is None:
            return None
        if successful_only and self.last_run.get("error"):
            return None
        return self.last_run

    async def scan_deals(self, trigger="auto"):
        self.calls.append((trigger, int(self.clock["now"])))
        self.last_run = {
            "finished_at": int(self.clock["now"]),
            "error": None,
            "scan_date": "1970-01-01",
        }
        return {"total": 3, "counts": {"good": 1, "needed": 1, "cautious": 1}}


def test_deals_scheduler_first_run_fires_and_schedules_next_morning(monkeypatch):
    clock = {"now": 2000.0}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        clock["now"] += float(seconds)
        await real_sleep(0)

    monkeypatch.setattr(service_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        fake = FakeDealsSchedulerService(clock, DEFAULT_DEALS_EXTRA_SLOTS)
        task = asyncio.create_task(service_module.deals_scheduler_loop(fake))
        for _ in range(200):
            if fake.calls:
                break
            await real_sleep(0)
        assert fake.calls, "每日折扣首次扫描没有触发"
        assert fake.calls[0] == ("auto", 2012.0)
        for _ in range(20):
            await real_sleep(0)
        # 2012 秒是北京时间 1970-01-01（周四）08:33:32，过了 08:15；
        # 下一次固定为次日（周五）北京时间 08:15，即 epoch 87300。
        assert fake.next_deals_at == 87300
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())


def test_deals_scheduler_runs_friday_extra_scan(monkeypatch):
    # 2026-12-25 周五 08:20:00，08:15 主扫描尚未执行。
    clock = {"now": float(bj(2026, 12, 25, 8, 20, 0))}
    monkeypatch.setattr(service_module.time, "time", lambda: clock["now"])
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        clock["now"] += float(seconds)
        await real_sleep(0)

    monkeypatch.setattr(service_module.asyncio, "sleep", fake_sleep)

    async def scenario():
        fake = FakeDealsSchedulerService(clock, DEFAULT_DEALS_EXTRA_SLOTS)
        task = asyncio.create_task(service_module.deals_scheduler_loop(fake))
        for _ in range(500):
            if len(fake.calls) >= 1:
                break
            await real_sleep(0)
        # 启动后 12 秒补做主扫描。
        assert fake.calls[0] == ("auto", bj(2026, 12, 25, 8, 20, 12))
        # 主扫描成功后，周五 08:45 还有一次追加复核。
        for _ in range(200):
            if len(fake.calls) >= 2:
                break
            await real_sleep(0)
        assert len(fake.calls) >= 2, "周五 08:45 追加复核没有触发"
        assert fake.calls[1] == ("auto", bj(2026, 12, 25, 8, 45, 0))
        for _ in range(50):
            await real_sleep(0)
        # 复核完成后排到周六 08:15。
        assert fake.next_deals_at == bj(2026, 12, 26, 8, 15, 0)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())
