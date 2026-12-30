"""每日折扣公开数据的 GitHub 同步。

只导出官网公开的折扣商品快照到独立 data 分支，不包含关注清单、价格快照、
访问密码或 SQLite 数据库文件。同步失败不会影响网站本身和本地数据。
"""

from __future__ import annotations

import json
import logging
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from .config import Settings
from .db import Database

logger = logging.getLogger(__name__)

TIER_LABELS = {"good": "好价购买", "needed": "按需购买", "cautious": "谨慎购买"}
# 公开 data 分支只保留最近 N 次成功扫描的逐次明细，避免仓库无限膨胀；
# 本地 SQLite 仍保留全部批次，按日归档 archive/ 也继续永久保留。
RUN_HISTORY_LIMIT = 30
PUBLIC_ITEM_FIELDS = (
    "product_id",
    "code",
    "name",
    "full_name",
    "gender",
    "gender_group",
    "season",
    "category",
    "price",
    "origin_price",
    "discount",
    "tier",
    "label",
    "status_label",
    "promo_begin",
    "promo_end",
    "image_url",
    "product_url",
)

DATA_README = """# uniqlo-price 折扣数据归档

本分支由 VPS 在每日折扣扫描完成后自动生成并推送，只包含优衣库中国官网公开的折扣商品数据，不包含关注清单、个人价格记录、访问密码或数据库文件。

## 文件

- `latest.json`：最新一天的完整快照（当天最后一次成功扫描）
- `archive/YYYY-MM-DD.json`：按天归档，保留当天最后一次成功扫描
- `runs/<run_id>.json`：最近 30 次成功扫描的完整明细（包括同一天的多次扫描），更早的逐次明细会自动清理
- `summary.json`：历史日期、扫描次数和档位汇总

## 分档规则

按官网原价折扣力度自动分类，仅供参考：

| 档位 | 规则 |
| --- | --- |
| 好价购买 `good` | 现价 ≤ 原价 × 50%（5折及以下） |
| 按需购买 `needed` | 5折 < 折扣 ≤ 7折 |
| 谨慎购买 `cautious` | 折扣 > 7折 |

## 主要字段

- `scan_date` / `captured_at`：扫描日期（北京时间）与时间戳
- `product_id`：官网内部商品 ID，用于拼接商品详情链接
- `code`：6 位货号
- `name` / `gender` / `gender_group` / `category` / `season`
- `price` / `origin_price` / `discount`
- `tier` / `tier_label`：折扣档位
- `label` / `status_label`：促销标签（限时特优 / 超值精选）
- `promo_begin`：促销开始时间戳（限时特优通常会给出，可能为空）
- `promo_end`：促销截止时间戳（可能为空）
- `image_url` / `product_url`：官网商品图与商品详情链接

数据仅供个人买前参考，最终价格、促销和库存以优衣库官网为准。
"""

DATA_GITATTRIBUTES = "* text=auto eol=lf\n*.json text eol=lf\n"


def _write_if_changed(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = text.encode("utf-8")
    try:
        if path.is_file() and path.read_bytes() == payload:
            return
    except OSError:
        pass
    path.write_bytes(payload)


def build_snapshot(scan_date: str, data: Dict[str, Any], schedule: str) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    counts = {"good": 0, "needed": 0, "cautious": 0}
    for raw in data.get("items") or []:
        item = {key: raw.get(key) for key in PUBLIC_ITEM_FIELDS}
        item["tier_label"] = TIER_LABELS.get(str(item.get("tier")), "")
        if item.get("tier") in counts:
            counts[str(item["tier"])] += 1
        items.append(item)
    snapshot = {
        "schema_version": 2,
        "source": "https://www.uniqlo.cn",
        "note": "公开折扣商品快照，仅供参考；价格和库存以官网为准。",
        "scan_date": scan_date,
        "captured_at": data.get("captured_at"),
        "timezone": "Asia/Shanghai",
        "schedule": schedule,
        "total": len(items),
        "counts": counts,
        "items": items,
    }
    for key in ("run_id", "trigger", "started_at"):
        if data.get(key) is not None:
            snapshot[key] = data.get(key)
    return snapshot


def dump_snapshot(snapshot: Dict[str, Any]) -> str:
    """顶部字段易读，items 每个商品一行紧凑 JSON，兼顾可读性和体积。"""
    meta = {key: value for key, value in snapshot.items() if key != "items"}
    meta_json = json.dumps(meta, ensure_ascii=False, indent=2)
    prefix = meta_json[:-2]  # 去掉结尾的 \n}
    item_lines = ",\n".join(
        "    " + json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        for item in snapshot.get("items") or []
    )
    if item_lines:
        return prefix + ',\n  "items": [\n' + item_lines + "\n  ]\n}\n"
    return prefix + ',\n  "items": []\n}\n'


def export_snapshots(db: Database, target_dir: Path, schedule: str) -> Dict[str, Any]:
    """把数据库里按天归档和每一次成功扫描的公开折扣数据导出到工作目录。"""
    target_dir = Path(target_dir)
    dates = db.get_deal_dates()
    if not dates:
        raise RuntimeError("数据库里还没有每日折扣数据")
    archive_dir = target_dir / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    summary_dates: List[Dict[str, Any]] = []
    latest_date = dates[-1]
    latest_text = ""
    for date in dates:
        data = db.get_deals_for_date(date)
        if not data or not data.get("items"):
            continue
        snapshot = build_snapshot(date, data, schedule)
        text = dump_snapshot(snapshot)
        _write_if_changed(archive_dir / (date + ".json"), text)
        summary_dates.append(
            {
                "date": date,
                "captured_at": snapshot["captured_at"],
                "total": snapshot["total"],
                "counts": snapshot["counts"],
            }
        )
        if date == latest_date:
            latest_text = text
    if not summary_dates:
        raise RuntimeError("数据库里没有可导出的折扣商品")
    _write_if_changed(target_dir / "latest.json", latest_text)
    # 最近 RUN_HISTORY_LIMIT 次成功扫描单独留一份，同一天手动重新扫描不会覆盖之前的明细。
    runs_dir = target_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    run_entries: List[Dict[str, Any]] = []
    for run in db.list_deal_runs(limit=RUN_HISTORY_LIMIT, successful_only=True):
        run_id = int(run["id"])
        run_data = db.get_deal_run_items(run_id)
        if not run_data or not run_data.get("items"):
            continue
        snapshot = build_snapshot(
            str(run_data.get("scan_date") or run.get("scan_date") or ""),
            {
                "captured_at": run_data.get("captured_at"),
                "items": run_data["items"],
                "run_id": run_id,
                "trigger": run.get("trigger"),
                "started_at": run.get("started_at"),
            },
            schedule,
        )
        _write_if_changed(runs_dir / (str(run_id) + ".json"), dump_snapshot(snapshot))
        run_entries.append(
            {
                "run_id": run_id,
                "scan_date": snapshot.get("scan_date"),
                "captured_at": snapshot.get("captured_at"),
                "trigger": run.get("trigger"),
                "total": snapshot["total"],
            }
        )
    keep_files = {str(entry["run_id"]) + ".json" for entry in run_entries}
    for old_file in runs_dir.glob("*.json"):
        if old_file.name not in keep_files:
            old_file.unlink()
    summary = {
        "schema_version": 2,
        "timezone": "Asia/Shanghai",
        "schedule": schedule,
        "latest_date": latest_date,
        "snapshot_count": len(summary_dates),
        "dates": list(reversed(summary_dates)),
        "run_count": len(run_entries),
        "runs_retained_limit": RUN_HISTORY_LIMIT,
        "runs": run_entries,
    }
    _write_if_changed(
        target_dir / "summary.json",
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
    )
    _write_if_changed(target_dir / "README.md", DATA_README)
    _write_if_changed(target_dir / ".gitattributes", DATA_GITATTRIBUTES)
    latest_meta = summary_dates[-1]
    return {
        "latest_date": latest_date,
        "snapshot_count": len(summary_dates),
        "run_count": len(run_entries),
        "total": latest_meta["total"],
        "counts": latest_meta["counts"],
    }


class GitHubDataSync:
    def __init__(self, settings: Settings, db: Database):
        self.settings = settings
        self.db = db
        self.enabled = bool(settings.github_sync)
        self.repo_url = (settings.github_repo_url or "").strip()
        self.branch = (settings.github_branch or "data").strip() or "data"
        self.sync_dir = Path(settings.github_sync_dir)
        self.key_path = Path(settings.github_key_path) if settings.github_key_path else None
        self.known_hosts = Path(settings.data_dir) / "github_known_hosts"

    def _git_env(self) -> Dict[str, str]:
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_AUTHOR_NAME"] = os.environ.get("UQ_GITHUB_AUTHOR_NAME", "xiaojin123333")
        env["GIT_AUTHOR_EMAIL"] = os.environ.get(
            "UQ_GITHUB_AUTHOR_EMAIL", "87757328+xiaojin123333@users.noreply.github.com"
        )
        env["GIT_COMMITTER_NAME"] = env["GIT_AUTHOR_NAME"]
        env["GIT_COMMITTER_EMAIL"] = env["GIT_AUTHOR_EMAIL"]
        uses_ssh = self.repo_url.startswith("git@") or self.repo_url.startswith("ssh://")
        if uses_ssh:
            if not self.key_path or not self.key_path.is_file():
                raise RuntimeError("找不到 GitHub Deploy Key 私钥：%s" % (self.key_path or "(未配置)"))
            self.known_hosts.parent.mkdir(parents=True, exist_ok=True)
            ssh_parts = [
                "ssh",
                "-i",
                str(self.key_path),
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "StrictHostKeyChecking=accept-new",
                "-o",
                "UserKnownHostsFile=%s" % self.known_hosts,
                "-o",
                "BatchMode=yes",
            ]
            env["GIT_SSH_COMMAND"] = " ".join(shlex.quote(part) for part in ssh_parts)
        elif self.repo_url.startswith("https://") or self.repo_url.startswith("http://"):
            # 中国大陆 VPS 上 GitHub SSH 端口经常不可达；HTTPS 使用 VPS 上已登录的 gh 凭据助手。
            env["GIT_CONFIG_COUNT"] = "2"
            env["GIT_CONFIG_KEY_0"] = "credential.helper"
            env["GIT_CONFIG_VALUE_0"] = ""
            env["GIT_CONFIG_KEY_1"] = "credential.helper"
            env["GIT_CONFIG_VALUE_1"] = "!gh auth git-credential"
            env["GH_PROMPT_DISABLED"] = "1"
        return env

    def _run(self, args: List[str], cwd: Path = None, check: bool = True, timeout: int = 120):
        command = ["git"] + list(args)
        try:
            proc = subprocess.run(
                command,
                cwd=str(cwd) if cwd else None,
                env=self._git_env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("VPS 上没有找到 git 命令") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("git 命令超时：%s" % " ".join(args)) from exc
        if check and proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            message = " | ".join(detail[-3:]) if detail else "exit %s" % proc.returncode
            raise RuntimeError(message[:500])
        return proc

    def _prepare_repo(self) -> None:
        self.sync_dir.parent.mkdir(parents=True, exist_ok=True)
        git_dir = self.sync_dir / ".git"
        if git_dir.is_dir():
            self._run(["fetch", "origin", self.branch], cwd=self.sync_dir, timeout=150)
            self._run(["reset", "--hard", "FETCH_HEAD"], cwd=self.sync_dir)
            return
        if self.sync_dir.exists():
            if self.sync_dir.is_dir() and not any(self.sync_dir.iterdir()):
                self.sync_dir.rmdir()
            else:
                shutil.rmtree(self.sync_dir)
        ls = self._run(["ls-remote", "--heads", self.repo_url, self.branch], check=False, timeout=90)
        if ls.returncode != 0:
            detail = (ls.stderr or ls.stdout or "").strip().splitlines()
            raise RuntimeError("无法访问 GitHub 仓库：%s" % (" | ".join(detail[-2:])[:400]))
        if ls.stdout.strip():
            self._run(
                ["clone", "--branch", self.branch, "--single-branch", self.repo_url, str(self.sync_dir)],
                timeout=180,
            )
        else:
            self.sync_dir.mkdir(parents=True, exist_ok=True)
            self._run(["init"], cwd=self.sync_dir)
            self._run(["symbolic-ref", "HEAD", "refs/heads/%s" % self.branch], cwd=self.sync_dir)
            self._run(["remote", "add", "origin", self.repo_url], cwd=self.sync_dir)

    def sync(self) -> Dict[str, Any]:
        if not self.enabled:
            return {"enabled": False, "synced": False}
        self._prepare_repo()
        schedule = "%02d:%02d" % (self.settings.deals_hour, self.settings.deals_minute)
        meta = export_snapshots(self.db, self.sync_dir, schedule)
        self._run(["add", "-A"], cwd=self.sync_dir)
        diff = self._run(["diff", "--cached", "--quiet"], cwd=self.sync_dir, check=False)
        if diff.returncode == 0:
            head = self._run(["rev-parse", "--short=12", "HEAD"], cwd=self.sync_dir, check=False)
            return {
                "enabled": True,
                "synced": False,
                "up_to_date": True,
                "branch": self.branch,
                "commit": head.stdout.strip() or None,
                **meta,
            }
        if diff.returncode != 1:
            raise RuntimeError("检查数据变更失败（git diff exit %s）" % diff.returncode)
        message = "data: update discount snapshot %s" % meta["latest_date"]
        self._run(["commit", "-m", message], cwd=self.sync_dir, timeout=120)
        self._run(
            ["push", "origin", "HEAD:refs/heads/%s" % self.branch],
            cwd=self.sync_dir,
            timeout=180,
        )
        head = self._run(["rev-parse", "--short=12", "HEAD"], cwd=self.sync_dir)
        return {
            "enabled": True,
            "synced": True,
            "up_to_date": False,
            "branch": self.branch,
            "commit": head.stdout.strip(),
            "message": message,
            **meta,
        }
