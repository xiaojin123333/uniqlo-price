"""运行配置：全部通过环境变量或项目根目录 .env 文件提供。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent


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


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    data_dir: Path
    host: str = "0.0.0.0"
    port: int = 8088
    refresh_interval: int = 21600
    deals_interval: int = 86400
    deals_hour: int = 8
    deals_minute: int = 15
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
    interval = _env_int("UQ_REFRESH_INTERVAL", 21600)
    # 自用工具：最低 5 分钟，避免配置失误后频繁请求官网。
    interval = max(300, interval)
    # 全站折扣扫描固定每天一次（北京时间），默认 08:15，官网促销通常在早上更新。
    deals_hour = min(23, max(0, _env_int("UQ_DEALS_HOUR", 8)))
    deals_minute = min(59, max(0, _env_int("UQ_DEALS_MINUTE", 15)))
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
        deals_interval=86400,
        deals_hour=deals_hour,
        deals_minute=deals_minute,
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
