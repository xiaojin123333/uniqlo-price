from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR, Settings
from app.main import create_app
from app.service import (
    classify_deal,
    classify_deal_category,
    classify_deal_gender,
    next_deal_target_after,
)

API_HEADERS = {"X-Requested-With": "uq-price"}


def raw_item(product_id, code, name, price, origin, label="concessional_rate", gender="男装"):
    return {
        "productCode": product_id,
        "code": code,
        "name4zhCN": name,
        "name": name,
        "productName4zhCN": name + " " + code,
        "gender4zhCN": gender,
        "sex": gender,
        "season4zhCN": "2026年冬季",
        "minPrice": price,
        "originPrice": origin,
        "maxPrice": price,
        "minVaryPrice": price,
        "maxVaryPrice": price,
        "label": label,
        "identity": [label, "pickUp"],
        "mainPic": "/hmall/test/" + product_id + "/main/first/561/1.jpg",
    }


@pytest.mark.parametrize(
    "price,origin,expected",
    [
        (199, 399, "good"),      # 约 4.99 折
        (200, 400, "good"),      # 正好 5 折
        (249, 399, "needed"),    # 约 6.24 折
        (280, 400, "needed"),    # 正好 7 折
        (299, 399, "cautious"),  # 约 7.49 折
        (399, 399, None),        # 无折扣
        (0, 399, None),
        (199, 0, None),
        (199, 100, None),        # 现价高于原价，数据异常不计入
        ("bad", 399, None),
    ],
)
def test_classify_deal_boundaries(price, origin, expected):
    assert classify_deal(price, origin) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("女装", "女装"),
        ("男装", "男装"),
        ("童装", "童装"),
        ("女童", "童装"),
        ("男童", "童装"),
        ("婴幼儿", "婴幼儿"),
        ("男女同款", "男女同款"),
        ("", "其他"),
        (None, "其他"),
    ],
)
def test_classify_deal_gender(raw, expected):
    assert classify_deal_gender(raw) == expected


@pytest.mark.parametrize(
    "name,expected",
    [
        ("羽绒服/连帽外套", "羽绒服/棉服"),
        ("PUFFTECH空气棉服茄克", "羽绒服/棉服"),
        ("休闲茄克/外套", "外套"),
        ("精纺美利奴羊毛圆领针织衫", "针织衫/开衫"),
        ("男装SUPIMACOTTON衬衫", "衬衫"),
        ("快干POLO衫/短袖", "POLO衫"),
        ("UTKAWS卫衣/长袖", "卫衣/运动衫"),
        ("摇粒绒半拉链套头衫", "卫衣/运动衫"),
        ("AIRism棉质T恤", "T恤"),
        ("Mickey＆Friends UT/长袖", "T恤"),
        ("宽松直筒牛仔裤", "裤装"),
        ("针织廓形长裤", "裤装"),
        ("无袖连衣裙", "连衣裙"),
        ("百褶半身裙", "裙装"),
        ("AIRism无痕短裤", "内衣/家居服"),
        ("HEATTECH袜子", "袜子/配件"),
        ("UTKAWS玩偶挂件", "袜子/配件"),
        ("柔软摇粒绒毛毯", "家居生活"),
        ("压线爬爬服/长袖", "婴幼儿连体衣"),
        ("未知的神秘单品", "其他"),
    ],
)
def test_classify_deal_category(name, expected):
    assert classify_deal_category(name) == expected


class FakeDealUpstream:
    def __init__(self):
        self.calls = []
        self.good = raw_item("u0000000000001", "500001", "好价测试外套", 199, 399, "time_doptimal", "男装")
        self.good["timeLimitedBegin"] = 1798156800000
        self.good["timeLimitedEnd"] = 1798646399000
        self.needed = raw_item("u0000000000002", "500002", "按需测试衬衫", 249, 399, "concessional_rate", "女装")
        self.cautious = raw_item("u0000000000003", "500003", "谨慎测试长裤", 299, 399, "concessional_rate", "男童")
        self.full_price = raw_item("u0000000000004", "500004", "原价测试袜子", 399, 399, "concessional_rate")
        self.closed = False

    async def search_by_identity(self, identity, page=1, page_size=100):
        self.calls.append((identity, page, page_size))
        if identity == "time_doptimal":
            items = [copy.deepcopy(self.good)]
        else:
            items = [
                copy.deepcopy(self.needed),
                copy.deepcopy(self.cautious),
                copy.deepcopy(self.full_price),
                copy.deepcopy(self.good),  # 重复商品：应去重并保留限时特优
            ]
        return items, len(items), page_size

    async def fetch_product(self, product_id):
        from tests.helpers import detail_payload

        payload = detail_payload()
        payload["product"]["product_id"] = product_id
        return payload

    async def aclose(self):
        self.closed = True


def make_settings(tmp_path, **overrides):
    options = dict(
        base_dir=BASE_DIR,
        data_dir=tmp_path / "data",
        scheduler_enabled=False,
        deals_refresh_cooldown=0,
        watchlist_refresh_cooldown=0,
    )
    options.update(overrides)
    return Settings(**options)


def test_deals_api_scan_tiers_dedupe_and_idempotency(tmp_path):
    fake = FakeDealUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)
    with TestClient(app) as client:
        empty = client.get("/api/deals")
        assert empty.status_code == 200
        assert empty.json()["scan_date"] is None
        assert empty.json()["total"] == 0
        assert empty.json()["items"] == []

        # 第一次手动扫描
        res = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert res.status_code == 200
        scan = res.json()
        assert scan["total"] == 3
        assert scan["counts"] == {"all": 3, "good": 1, "needed": 1, "cautious": 1}
        # 两类促销各请求一页，pageSize=100；原价无折扣商品不计入
        assert fake.calls == [
            ("time_doptimal", 1, 100),
            ("concessional_rate", 1, 100),
        ]

        data = client.get("/api/deals").json()
        assert data["total"] == 3
        assert data["scan_date"] is not None
        assert data["captured_at"] is not None
        assert [item["tier"] for item in data["items"]] == ["good", "needed", "cautious"]
        assert [item["code"] for item in data["items"]] == ["500001", "500002", "500003"]
        good = data["items"][0]
        assert good["price"] == 199
        assert good["origin_price"] == 399
        assert good["status_label"] == "限时特优"
        assert good["promo_begin"] == 1798156800
        assert good["promo_end"] == 1798646399
        assert good["followed"] is False
        assert good["gender_group"] == "男装"
        assert good["category"] == "外套"
        assert good["image_url"].startswith("https://www.uniqlo.cn/hmall/test/")
        assert good["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000000001"
        assert data["items"][1]["gender_group"] == "女装"
        assert data["items"][1]["category"] == "衬衫"
        assert data["items"][2]["gender_group"] == "童装"
        assert data["items"][2]["category"] == "裤装"

        status = client.get("/api/status").json()
        assert status["deals"] == {
            "scan_date": data["scan_date"],
            "is_today": True,
            "captured_at": data["captured_at"],
            "total": 3,
            "counts": {"good": 1, "needed": 1, "cautious": 1},
        }
        assert status["deals_interval"] == 86400
        assert status["deals_schedule"] == "08:15"
        assert data["schedule"] == "08:15"
        assert data["extra_schedule"] == ["周五 08:45"]
        assert data["is_today"] is True
        assert data["today"] == data["scan_date"]
        assert status["next_deals_at"] is not None
        assert status["deals_extra_schedule"] == ["周五 08:45"]
        assert status["next_deals_at"] == next_deal_target_after(data["captured_at"], make_settings(tmp_path))

        # 同一天再次扫描：整天替换，不产生重复行
        res2 = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert res2.status_code == 200
        assert res2.json()["total"] == 3
        data2 = client.get("/api/deals").json()
        assert data2["total"] == 3
        assert len({item["product_id"] for item in data2["items"]}) == 3
        # 同一天再次扫描：页面取最新一次，但两次扫描的明细都按 run_id 保留。
        runs = data2["recent_runs"]
        assert len(runs) == 2
        assert runs[0]["id"] > runs[1]["id"]
        for run in runs:
            saved = app.state.db.get_deal_run_items(run["id"])
            assert saved is not None
            assert len(saved["items"]) == 3
        assert "promo_begin" in data2["items"][0]
        # 关注状态会同步到折扣列表
        client.post("/api/watchlist/u0000000000001", headers=API_HEADERS)
        data3 = client.get("/api/deals").json()
        assert data3["items"][0]["followed"] is True
    assert fake.closed is True


def test_deals_refresh_failure_keeps_previous_scan(tmp_path):
    fake = FakeDealUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)
    with TestClient(app) as client:
        assert client.post("/api/deals/refresh", headers=API_HEADERS).status_code == 200
        first = client.get("/api/deals").json()
        assert first["total"] == 3

        async def broken(*args, **kwargs):
            from app.uniqlo import UpstreamError
            raise UpstreamError("官网暂时不可达（模拟）")

        fake.search_by_identity = broken
        res = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert res.status_code == 502
        assert "模拟" in res.json()["detail"]
        # 扫描失败不能清掉上一次成功的数据
        still = client.get("/api/deals").json()
        assert still["total"] == 3
        assert still["scan_date"] == first["scan_date"]
        assert still["last_run"]["error"].startswith("官网暂时不可达")


def test_deals_refresh_rejects_abnormally_small_result(tmp_path):
    fake = FakeDealUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)
    with TestClient(app) as client:
        first = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert first.status_code == 200
        before = client.get("/api/deals").json()
        assert before["total"] == 3

        # 模拟官网接口异常只返回 1 款（不足上次 3 款的 50%）：不能覆盖完整数据。
        fake.needed["minPrice"] = 399
        fake.cautious["minPrice"] = 399
        res = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert res.status_code == 502
        assert "数量异常" in res.json()["detail"]
        still = client.get("/api/deals").json()
        assert still["total"] == 3
        assert still["captured_at"] == before["captured_at"]
        assert "数量异常" in still["last_run"]["error"]
        # 被拒绝的那次扫描不会留下“成功扫描”明细。
        assert len(still["recent_runs"]) == 1


def test_deals_manual_refresh_cooldown(tmp_path):
    fake = FakeDealUpstream()
    app = create_app(make_settings(tmp_path, deals_refresh_cooldown=60), upstream=fake)
    with TestClient(app) as client:
        assert client.post("/api/deals/refresh").status_code == 403
        first = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert first.status_code == 200
        second = client.post("/api/deals/refresh", headers=API_HEADERS)
        assert second.status_code == 429
        assert "秒后再试" in second.json()["detail"]
        assert int(second.headers["retry-after"]) >= 1
        data = client.get("/api/deals").json()
        assert len(data["recent_runs"]) == 1
        assert data["total"] == 3
