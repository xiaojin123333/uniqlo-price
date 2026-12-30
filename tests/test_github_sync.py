from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from app.config import BASE_DIR, Settings
from app.db import Database
from app.github_sync import GitHubDataSync, build_snapshot, dump_snapshot


def deal_item(product_id, code, name, price, origin, tier, gender_group, category, label):
    return {
        "product_id": product_id,
        "code": code,
        "name": name,
        "full_name": name + " " + code,
        "gender": gender_group,
        "gender_group": gender_group,
        "season": "2026年冬季",
        "price": price,
        "origin_price": origin,
        "discount": round(price / origin, 2),
        "label": label,
        "status_label": "限时特优" if label == "time_doptimal" else "超值精选",
        "tier": tier,
        "category": category,
        "image_url": "https://www.uniqlo.cn/hmall/test/%s/main/first/561/1.jpg" % product_id,
        "product_url": "https://www.uniqlo.cn/product-detail.html?productCode=%s" % product_id,
        "promo_begin": 1798156800 if label == "time_doptimal" else None,
        "promo_end": 1799337600,
        # 故意附带非公开字段，导出时不应出现
        "following": True,
        "secret": "must-not-export",
    }


def add_day(db, date, captured_at, items):
    run_id = db.create_deal_run("auto", captured_at)
    db.replace_daily_deals(date, items, run_id, captured_at)
    good = sum(1 for item in items if item["tier"] == "good")
    needed = sum(1 for item in items if item["tier"] == "needed")
    cautious = sum(1 for item in items if item["tier"] == "cautious")
    db.finish_deal_run(run_id, captured_at, len(items), len(items), good, needed, cautious, scan_date=date)


def test_snapshot_contains_only_public_fields():
    item = deal_item("u0000000000001", "500001", "好价测试外套", 199.0, 399.0, "good", "女装", "外套", "time_doptimal")
    snapshot = build_snapshot("2026-12-29", {"captured_at": 1000, "items": [item]}, "08:15")
    assert snapshot["total"] == 1
    assert snapshot["counts"] == {"good": 1, "needed": 0, "cautious": 0}
    exported = snapshot["items"][0]
    assert exported["tier_label"] == "好价购买"
    assert exported["gender_group"] == "女装"
    assert exported["category"] == "外套"
    assert exported["promo_begin"] == 1798156800
    assert "following" not in exported
    assert "secret" not in exported
    text = dump_snapshot(snapshot)
    parsed = json.loads(text)
    assert parsed["scan_date"] == "2026-12-29"
    assert parsed["items"][0]["code"] == "500001"
    assert "must-not-export" not in text


@pytest.mark.skipif(not shutil.which("git"), reason="需要本机安装 git 才能测试数据分支同步")
def test_github_data_sync_creates_branch_and_keeps_history(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    data_dir = tmp_path / "data"
    db = Database(data_dir / "uqprice.db")
    db.init_schema()
    day1 = [
        deal_item("u0000000000001", "500001", "好价测试外套", 199.0, 399.0, "good", "女装", "外套", "time_doptimal"),
        deal_item("u0000000000002", "500002", "按需测试衬衫", 249.0, 399.0, "needed", "男装", "衬衫", "concessional_rate"),
    ]
    day2 = [
        deal_item("u0000000000003", "500003", "谨慎测试长裤", 299.0, 399.0, "cautious", "童装", "裤装", "concessional_rate"),
    ]
    add_day(db, "2026-12-29", 1798535860, day1)
    settings = Settings(
        base_dir=BASE_DIR,
        data_dir=data_dir,
        scheduler_enabled=False,
        github_sync=True,
        github_repo_url=str(remote),
        github_branch="data",
        github_key_path="",
        github_sync_dir=str(data_dir / "github-sync"),
    )
    sync = GitHubDataSync(settings, db)

    first = sync.sync()
    assert first["enabled"] is True
    assert first["synced"] is True
    assert first["branch"] == "data"
    assert first["latest_date"] == "2026-12-29"
    assert first["snapshot_count"] == 1
    assert first["run_count"] == 1
    assert first["total"] == 2
    assert first["counts"] == {"good": 1, "needed": 1, "cautious": 0}
    assert first["commit"]

    # 没变化时不产生无意义的重复提交
    second = sync.sync()
    assert second["synced"] is False
    assert second["up_to_date"] is True
    assert second["commit"] == first["commit"]

    # 第二天扫描：新增当天快照，同时保留第一天历史
    add_day(db, "2026-12-30", 1798622260, day2)
    third = sync.sync()
    assert third["synced"] is True
    assert third["latest_date"] == "2026-12-30"
    assert third["snapshot_count"] == 2
    assert third["run_count"] == 2
    assert third["total"] == 1
    assert third["commit"] != first["commit"]

    check = tmp_path / "check-clone"
    subprocess.run(
        ["git", "clone", "--quiet", "--branch", "data", str(remote), str(check)],
        check=True,
        capture_output=True,
    )
    latest = json.loads((check / "latest.json").read_text(encoding="utf-8"))
    assert latest["scan_date"] == "2026-12-30"
    assert latest["total"] == 1
    assert latest["items"][0]["category"] == "裤装"
    assert latest["items"][0]["tier_label"] == "谨慎购买"
    day1_file = json.loads((check / "archive" / "2026-12-29.json").read_text(encoding="utf-8"))
    assert day1_file["scan_date"] == "2026-12-29"
    assert day1_file["total"] == 2
    assert [item["code"] for item in day1_file["items"]] == ["500001", "500002"]
    day2_file = json.loads((check / "archive" / "2026-12-30.json").read_text(encoding="utf-8"))
    assert day2_file["total"] == 1
    summary = json.loads((check / "summary.json").read_text(encoding="utf-8"))
    assert summary["snapshot_count"] == 2
    assert summary["run_count"] == 2
    assert [entry["date"] for entry in summary["dates"]] == ["2026-12-30", "2026-12-29"]
    # 每次成功扫描都有一份独立明细，顶部带 run_id 和触发方式。
    run1 = json.loads((check / "runs" / "1.json").read_text(encoding="utf-8"))
    run2 = json.loads((check / "runs" / "2.json").read_text(encoding="utf-8"))
    assert run1["run_id"] == 1 and run1["trigger"] == "auto"
    assert run1["total"] == 2 and run1["items"][0]["promo_begin"] == 1798156800
    assert run2["run_id"] == 2 and run2["total"] == 1
    assert (check / "README.md").is_file()
    assert (check / ".gitattributes").is_file()
    # 数据分支不包含任何个人/数据库文件
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=str(check), check=True, capture_output=True, text=True
    ).stdout.splitlines()
    assert set(tracked) == {
        ".gitattributes",
        "README.md",
        "archive/2026-12-29.json",
        "archive/2026-12-30.json",
        "latest.json",
        "runs/1.json",
        "runs/2.json",
        "summary.json",
    }
    # main 分支不受影响
    main_remote = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", "refs/heads/main"],
        cwd=str(remote),
    )
    assert main_remote.returncode != 0


@pytest.mark.skipif(not shutil.which("git"), reason="需要本机安装 git 才能测试数据分支同步")
def test_github_run_history_keeps_only_recent_limit(tmp_path, monkeypatch):
    import app.github_sync as github_sync_module

    monkeypatch.setattr(github_sync_module, "RUN_HISTORY_LIMIT", 2)
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    data_dir = tmp_path / "data"
    db = Database(data_dir / "uqprice.db")
    db.init_schema()
    settings = Settings(
        base_dir=BASE_DIR,
        data_dir=data_dir,
        scheduler_enabled=False,
        github_sync=True,
        github_repo_url=str(remote),
        github_branch="data",
        github_sync_dir=str(data_dir / "github-sync"),
    )
    sync = GitHubDataSync(settings, db)

    def add_run(index, captured_at):
        item = deal_item(
            "u000000000000%d" % index,
            "50000%d" % index,
            "测试商品%d" % index,
            199.0,
            399.0,
            "good",
            "女装",
            "外套",
            "concessional_rate",
        )
        run_id = db.create_deal_run("auto", captured_at)
        db.replace_daily_deals("2026-12-30", [item], run_id, captured_at)
        db.finish_deal_run(run_id, captured_at, 1, 1, 1, 0, 0, scan_date="2026-12-30")
        return run_id

    first_run = add_run(1, 1798622200)
    first = sync.sync()
    assert first["run_count"] == 1
    second_run = add_run(2, 1798622300)
    third_run = add_run(3, 1798622400)
    third = sync.sync()
    assert third["run_count"] == 2

    check = tmp_path / "check-clone"
    subprocess.run(
        ["git", "clone", "--quiet", "--branch", "data", str(remote), str(check)],
        check=True,
        capture_output=True,
    )
    # 公开分支只保留最近 2 次，之前已推送的旧文件也会被清理；本地数据库仍保留全部 3 次。
    assert sorted(path.name for path in (check / "runs").glob("*.json")) == [
        "%s.json" % second_run,
        "%s.json" % third_run,
    ]
    summary = json.loads((check / "summary.json").read_text(encoding="utf-8"))
    assert summary["run_count"] == 2
    assert summary["runs_retained_limit"] == 2
    assert [entry["run_id"] for entry in summary["runs"]] == [third_run, second_run]
    assert first_run not in [entry["run_id"] for entry in summary["runs"]]
    assert len(db.list_deal_runs(limit=100)) == 3
    # 按日归档仍然保留。
    assert (check / "archive" / "2026-12-30.json").is_file()
