from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR, Settings
from app.main import create_app
from app.service import classify_deal


def raw_item(product_id, code, name, price, origin, label="concessional_rate"):
    return {
        "productCode": product_id,
        "code": code,
        "name4zhCN": name,
        "name": name,
        "productName4zhCN": name + " " + code,
        "gender4zhCN": "男装",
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


class FakeDealUpstream:
    def __init__(self):
        self.calls = []
        self.good = raw_item("u0000000000001", "500001", "好价测试外套", 199, 399, "time_doptimal")
        self.needed = raw_item("u0000000000002", "500002", "按需测试上衣", 249, 399, "concessional_rate")
        self.cautious = raw_item("u0000000000003", "500003", "谨慎测试裤子", 299, 399, "concessional_rate")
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


def make_settings(tmp_path):
    return Settings(base_dir=BASE_DIR, data_dir=tmp_path / "data", scheduler_enabled=False)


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
        res = client.post("/api/deals/refresh")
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
        assert good["followed"] is False
        assert good["image_url"].startswith("https://www.uniqlo.cn/hmall/test/")
        assert good["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000000001"

        status = client.get("/api/status").json()
        assert status["deals"] == {
            "scan_date": data["scan_date"],
            "captured_at": data["captured_at"],
            "total": 3,
            "counts": {"good": 1, "needed": 1, "cautious": 1},
        }
        assert status["deals_interval"] == 86400
        assert status["next_deals_at"] is not None

        # 同一天再次扫描：整天替换，不产生重复行
        res2 = client.post("/api/deals/refresh")
        assert res2.status_code == 200
        assert res2.json()["total"] == 3
        data2 = client.get("/api/deals").json()
        assert data2["total"] == 3
        assert len({item["product_id"] for item in data2["items"]}) == 3
        # 关注状态会同步到折扣列表
        client.post("/api/watchlist/u0000000000001")
        data3 = client.get("/api/deals").json()
        assert data3["items"][0]["followed"] is True
    assert fake.closed is True


def test_deals_refresh_failure_keeps_previous_scan(tmp_path):
    fake = FakeDealUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)
    with TestClient(app) as client:
        assert client.post("/api/deals/refresh").status_code == 200
        first = client.get("/api/deals").json()
        assert first["total"] == 3

        async def broken(*args, **kwargs):
            from app.uniqlo import UpstreamError
            raise UpstreamError("官网暂时不可达（模拟）")

        fake.search_by_identity = broken
        res = client.post("/api/deals/refresh")
        assert res.status_code == 502
        assert "模拟" in res.json()["detail"]
        # 扫描失败不能清掉上一次成功的数据
        still = client.get("/api/deals").json()
        assert still["total"] == 3
        assert still["scan_date"] == first["scan_date"]
        assert still["last_run"]["error"].startswith("官网暂时不可达")
