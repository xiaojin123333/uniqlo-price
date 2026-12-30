from __future__ import annotations

from app.config import (
    DEFAULT_REFRESH_SLOTS,
    format_deal_extra_slots,
    load_settings,
    parse_deal_extra_slots,
    parse_refresh_slots,
    slots_from_interval,
)


def test_parse_refresh_slots_sorts_dedupes_and_ignores_invalid():
    raw = "12:05, 00:05;04:05，08:05 16:05,20:05,25:00,bad,08:05"
    assert parse_refresh_slots(raw) == DEFAULT_REFRESH_SLOTS
    assert parse_refresh_slots("") == ()
    assert parse_refresh_slots("not-a-time") == ()


def test_legacy_interval_maps_to_fixed_slots_anchored_at_0805():
    assert slots_from_interval(14400) == DEFAULT_REFRESH_SLOTS
    assert slots_from_interval(21600) == ("02:05", "08:05", "14:05", "20:05")
    assert slots_from_interval(43200) == ("08:05", "20:05")
    assert slots_from_interval(86400) == ("08:05",)


def test_parse_deal_extra_slots_supports_weekday_names_and_disable():
    parsed = parse_deal_extra_slots("FRI 08:45, sat 09:00，周五 08:45，BAD 10:00，SUN 25:00")
    assert parsed == ((4, 8, 45), (5, 9, 0))
    assert format_deal_extra_slots(parsed) == ("周五 08:45", "周六 09:00")
    assert parse_deal_extra_slots("") == ()


def test_load_settings_default_slots_and_explicit_override(monkeypatch):
    monkeypatch.delenv("UQ_REFRESH_SLOTS", raising=False)
    monkeypatch.delenv("UQ_REFRESH_INTERVAL", raising=False)
    monkeypatch.delenv("UQ_DEALS_EXTRA_SLOTS", raising=False)
    settings = load_settings()
    assert settings.refresh_slots == DEFAULT_REFRESH_SLOTS
    assert settings.deals_extra_slots == ((4, 8, 45),)
    assert settings.retry_delay == 900

    monkeypatch.setenv("UQ_REFRESH_SLOTS", "06:10,18:10,bad")
    settings = load_settings()
    assert settings.refresh_slots == ("06:10", "18:10")
    assert settings.refresh_interval == 43200

    # 显式留空表示关闭周五追加扫描；仍是每天 08:15 一次。
    monkeypatch.setenv("UQ_DEALS_EXTRA_SLOTS", "")
    assert load_settings().deals_extra_slots == ()
