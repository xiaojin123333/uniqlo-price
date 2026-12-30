"""运行配置：全部通过环境变量或项目根目录 .env 文件提供。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent

# 关注商品默认在每天这些北京时间档期刷新（4 小时一轮，08:05 覆盖官网周五换档）。
DEFAULT_REFRESH_SLOTS: Tuple[str, ...] = (
    "00:05",
    "04:05",
    "08:05",
    "12:05",
    "16:05",
    "20:05",
)
# 每日折扣扫描除每天 08:15 外，默认周五 08:45 再复核一次（weekday: 周一=0）。
DEFAULT_DEALS_EXTRA_SLOTS: Tuple[Tuple[int, int, int], ...] = ((4, 8, 45),)
WEEKDAY_ALIASES = {
    "MON": 0,
    "TUE": 1,
    "WED": 2,
    "THU": 3,
    "FRI": 4,
    "SAT": 5,
    "SUN": 6,
    "周一": 0,
    "周二": 1,
    "周三": 2,
    "周四": 3,
    "周五": 4,
    "周六": 5,
    "周日": 6,
    "周天": 6,
}
WEEKDAY_NAMES_CN = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")


def _load_dotenv(path: Path) -> None:
    """极简 .env 加载器，不覆盖已存在的环境变量。"""
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.environ.get(name, "")).strip())
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(str(os.environ.get(name, "")).strip())
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = str(os.environ.get(name, "")).strip().lower()
    if not raw:
        return default
    return raw not in ("0", "false", "no", "off")


def parse_refresh_slots(raw: str) -> Tuple[str, ...]:
    """解析 UQ_REFRESH_SLOTS，例如 "00:05,04:05,08:05"。无效项忽略。"""
    result = set()
    for token in re.split(r"[\s,，;；]+", str(raw or "").strip()):
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", token)
        if not match:
            continue
        hour, minute = int(match.group(1)), int(match.group(2))
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            result.add((hour, minute))
    return tuple(f"{hour:02d}:{minute:02d}" for hour, minute in sorted(result))


def slots_from_interval(interval_seconds: int) -> Tuple[str, ...]:
    """兼容旧版 UQ_REFRESH_INTERVAL：换算为以 08:05 为锚点的固定档期。"""
    interval = max(300, int(interval_seconds))
    count = max(1, min(288, 86400 // interval))
    step_minutes = max(1, (86400 // count) // 60)
    anchor = 8 * 60 + 5
    minutes = sorted({(anchor + index * step_minutes) % 1440 for index in range(count)})
    return tuple(f"{value // 60:02d}:{value % 60:02d}" for value in minutes)


def parse_deal_extra_slots(raw: str) -> Tuple[Tuple[int, int, int], ...]:
    """解析 UQ_DEALS_EXTRA_SLOTS，例如 "FRI 08:45,SAT 09:00"；空串表示不追加。"""
    result = set()
    for entry in re.split(r"[,，;；]+", str(raw or "").strip()):
        match = re.fullmatch(r"(\S+?)\s+(\d{1,2}):(\d{2})", entry.strip())
        if not match:
            continue
        weekday = WEEKDAY_ALIASES.get(match.group(1).upper())
        hour, minute = int(match.group(2)), int(match.group(3))
        if weekday is not None and 0 <= hour <= 23 and 0 <= minute <= 59:
            result.add((weekday, hour, minute))
    return tuple(sorted(result))


def format_deal_extra_slots(slots: Tuple[Tuple[int, int, int], ...]) -> Tuple[str, ...]:
    return tuple(f"{WEEKDAY_NAMES_CN[weekday]} {hour:02d}:{minute:02d}" for weekday, hour, minute in slots)


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    data_dir: Path
    host: str = "0.0.0.0"
    port: int = 8088
    # refresh_interval 仅为兼容旧接口/前端保留；新调度按 refresh_slots 的固定时刻执行。
    refresh_interval: int = 14400
    refresh_slots: Tuple[str, ...] = DEFAULT_REFRESH_SLOTS
    retry_delay: int = 900
    # 手动刷新冷却（秒）：个人自用，防止连点或脚本误触发频繁抓取；不影响定时任务。
    watchlist_refresh_cooldown: float = 15.0
    deals_refresh_cooldown: float = 60.0
    deals_interval: int = 86400
    deals_hour: int = 8
    deals_minute: int = 15
    deals_extra_slots: Tuple[Tuple[int, int, int], ...] = DEFAULT_DEALS_EXTRA_SLOTS
    github_sync: bool = False
    github_repo_url: str = "git@github.com:xiaojin123333/uniqlo-price.git"
    github_branch: str = "data"
    github_key_path: str = ""
    github_sync_dir: str = ""
    access_password: str = ""
    scheduler_enabled: bool = True
    request_timeout: float = 20.0
    proxy: Optional[str] = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "uqprice.db"

    @property
    def static_dir(self) -> Path:
        return self.base_dir / "app" / "static"


def load_settings() -> Settings:
    _load_dotenv(BASE_DIR / ".env")
    data_dir = Path(os.environ.get("UQ_DATA_DIR", "").strip() or str(BASE_DIR / "data"))
    if not data_dir.is_absolute():
        data_dir = (BASE_DIR / data_dir).resolve()
    interval = max(300, _env_int("UQ_REFRESH_INTERVAL", 14400))
    raw_slots = os.environ.get("UQ_REFRESH_SLOTS")
    if raw_slots is not None and raw_slots.strip():
        refresh_slots = parse_refresh_slots(raw_slots) or DEFAULT_REFRESH_SLOTS
        interval = max(300, 86400 // len(refresh_slots))
    elif "UQ_REFRESH_INTERVAL" in os.environ:
        # 兼容旧 .env：保留自定义间隔，但换算为固定档期，不再随完成时间漂移。
        refresh_slots = slots_from_interval(interval)
        interval = max(300, 86400 // len(refresh_slots))
    else:
        refresh_slots = DEFAULT_REFRESH_SLOTS
        interval = 14400
    retry_delay = min(3600, max(60, _env_int("UQ_RETRY_DELAY", 900)))
    # 全站折扣扫描固定每天一次（北京时间），默认 08:15，官网促销通常在早上更新。
    deals_hour = min(23, max(0, _env_int("UQ_DEALS_HOUR", 8)))
    deals_minute = min(59, max(0, _env_int("UQ_DEALS_MINUTE", 15)))
    if "UQ_DEALS_EXTRA_SLOTS" in os.environ:
        deals_extra_slots = parse_deal_extra_slots(os.environ.get("UQ_DEALS_EXTRA_SLOTS", ""))
    else:
        deals_extra_slots = DEFAULT_DEALS_EXTRA_SLOTS
    port = _env_int("UQ_PORT", 8088)
    port = min(65535, max(1, port))
    timeout = _env_float("UQ_REQUEST_TIMEOUT", 20.0)
    timeout = min(60.0, max(5.0, timeout))
    proxy = os.environ.get("UQ_PROXY", "").strip() or None
    github_sync = _env_bool("UQ_GITHUB_SYNC", False)
    github_repo_url = os.environ.get("UQ_GITHUB_REPO", "").strip() or "git@github.com:xiaojin123333/uniqlo-price.git"
    github_branch = os.environ.get("UQ_GITHUB_BRANCH", "data").strip() or "data"
    github_key_path = os.environ.get("UQ_GITHUB_KEY", "").strip() or str(BASE_DIR / "secrets" / "github_deploy_key")
    github_sync_dir = os.environ.get("UQ_GITHUB_SYNC_DIR", "").strip() or str(data_dir / "github-sync")
    return Settings(
        base_dir=BASE_DIR,
        data_dir=data_dir,
        host=os.environ.get("UQ_HOST", "0.0.0.0").strip() or "0.0.0.0",
        port=port,
        refresh_interval=interval,
        refresh_slots=refresh_slots,
        retry_delay=retry_delay,
        deals_interval=86400,
        deals_hour=deals_hour,
        deals_minute=deals_minute,
        deals_extra_slots=deals_extra_slots,
        github_sync=github_sync,
        github_repo_url=github_repo_url,
        github_branch=github_branch,
        github_key_path=github_key_path,
        github_sync_dir=github_sync_dir,
        access_password=os.environ.get("UQ_ACCESS_PASSWORD", "").strip(),
        scheduler_enabled=_env_bool("UQ_SCHEDULER", True),
        request_timeout=timeout,
        proxy=proxy,
    )
