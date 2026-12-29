from __future__ import annotations

import pytest

from app.uniqlo import (
    UpstreamError,
    discount_ratio,
    normalize_image_url,
    normalize_product_detail,
    normalize_search_item,
    sniff_image_type,
    stock_label,
)
from tests.helpers import detail_payload, load_fixture, search_fixture


def test_normalize_search_item_from_official_fixture():
    raw = search_fixture()["resp"][1][0]
    item = normalize_search_item(raw)
    assert item is not None
    assert item["product_id"] == "u0000000073852"
    assert item["code"] == "486819"
    assert item["name"] == "PUFFTECH空气棉服便携式茄克"
    assert item["price"] == 199
    assert item["origin_price"] == 399
    assert item["discount"] == pytest.approx(0.5)
    assert item["label"] == "concessional_rate"
    assert item["status_label"] == "超值精选"
    assert item["is_new"] is False
    assert item["image_url"] == "https://www.uniqlo.cn/hmall/test/u0000000073852/main/first/561/1.jpg"
    assert item["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000073852"


def test_normalize_search_item_new_product_and_label_priority():
    raw = {
        "productCode": "u0000000078517",
        "code": "491683",
        "name4zhCN": "休闲V领针织衫",
        "productName4zhCN": "男装 休闲V领针织衫 491683",
        "gender4zhCN": "男装",
        "season4zhCN": "2026年冬季",
        "minPrice": 249,
        "originPrice": 249,
        "label": "",
        "identity": ["pickUp", "concessional_rate", "time_doptimal"],
        "mainPic": "/hmall/test/u0000000078517/main/first/561/1.jpg",
    }
    item = normalize_search_item(raw)
    assert item is not None
    assert item["label"] == "time_doptimal"
    assert item["status_label"] == "限时特优"
    assert item["discount"] is None
    assert item["is_new"] is False

    raw["identity"] = ["new_product", "pickUp"]
    raw["label"] = "new_product"
    item = normalize_search_item(raw)
    assert item is not None
    assert item["status_label"] == "新品"
    assert item["is_new"] is True


def test_normalize_search_item_invalid_returns_none():
    assert normalize_search_item({"code": "123456"}) is None
    assert normalize_search_item({"productCode": "u1"}) is None
    assert normalize_search_item("not a dict") is None  # type: ignore[arg-type]


def test_discount_ratio():
    assert discount_ratio(249, 399) == 0.62
    assert discount_ratio(399, 399) is None
    assert discount_ratio(499, 399) is None
    assert discount_ratio("abc", 399) is None
    assert discount_ratio(199, 0) is None


def test_normalize_product_detail_merges_price_metadata_and_stock():
    payload = detail_payload()
    product = payload["product"]
    assert product["product_id"] == "u0000000074907"
    assert product["code"] == "487517"
    assert product["name"] == "立领茄克/摇粒绒内里"
    assert product["price"] == 249
    assert product["origin_price"] == 399
    assert product["discount"] == 0.62
    assert product["label"] == "time_doptimal"
    assert product["status_label"] == "限时特优"
    assert product["promo_begin"] == 1798156800
    assert product["promo_end"] == 1799337599
    assert product["gender"] == "女装/男女同款"
    assert product["season"] == "2026年秋季"
    assert product["image_url"] == "https://www.uniqlo.cn/hmall/test/u0000000074907/main/first/561/1.jpg"
    assert product["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000074907"

    skus = payload["skus"]
    colors = payload["colors"]
    assert len(skus) == 21
    assert len(colors) == 3
    # 价格用实时详情接口的现价，而不是静态资料里的旧价 399。
    assert {sku["price"] for sku in skus} == {249}

    first = colors[0]
    assert first["color_name"] == "米色"
    assert first["style_text"] == "31 米色"
    assert [size["size"] for size in first["sizes"]] == ["XS", "S", "M", "L", "XL", "XXL", "3XL"]
    assert first["sizes"][0]["stock_label"] == "有货"
    assert first["sizes"][0]["in_stock"] is True
    assert first["sizes"][5]["stock"] == 1
    assert first["sizes"][5]["stock_label"] == "仅剩1件"
    assert first["sizes"][6]["stock_label"] == "仅剩2件"

    all_sizes = [size for color in colors for size in color["sizes"]]
    assert any(not size["in_stock"] and size["stock_label"] == "无货" for size in all_sizes)

    summary = payload["stock_summary"]
    assert summary["has_stock"] is True
    assert summary["total_skus"] == 21
    assert summary["available_skus"] == 20


def test_normalize_product_detail_without_rows_raises_upstream_error():
    static = load_fixture("static_487517.json")
    static["rows"] = []
    with pytest.raises(UpstreamError):
        normalize_product_detail(
            load_fixture("detail_487517.json"),
            static,
            load_fixture("stock_487517.json"),
            "u0000000074907",
        )


def test_stock_label_thresholds():
    assert stock_label(0, True) == "无货"
    assert stock_label(5, False) == "不可售"
    assert stock_label(1, True) == "仅剩1件"
    assert stock_label(2, True) == "仅剩2件"
    assert stock_label(5, True) == "仅剩5件"
    assert stock_label(6, True) == "有货"
    assert stock_label(20, True) == "有货"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.uniqlo.cn/hmall/test/u0000000074907/main/first/561/1.jpg",
        "https://www.uniqlo.cn/hmall/test/u0000000073852/main/first/561/1.jpg?x=1",
    ],
)
def test_normalize_image_url_accepts_official_paths(url):
    normalized = normalize_image_url(url)
    assert normalized.startswith("https://www.uniqlo.cn/hmall/test/")
    assert normalized.endswith(".jpg")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://www.uniqlo.cn/hmall/test/a/1.jpg",
        "https://evil.example/hmall/test/a/1.jpg",
        "https://www.uniqlo.cn.evil.example/hmall/test/a/1.jpg",
        "https://www.uniqlo.cn/hmall/test/../../etc/passwd.jpg",
        "https://www.uniqlo.cn/hmall/test/%2e%2e/%2e%2e/secret.jpg",
        "https://www.uniqlo.cn/hmall/test/%5c..%5csecret.jpg",
        "https://www.uniqlo.cn/data/products/spu/zh_CN/u1.json",
        "https://www.uniqlo.cn/hmall/test/a/1.svg",
        "file:///etc/passwd.jpg",
    ],
)
def test_normalize_image_url_rejects_non_official_or_unsafe(url):
    with pytest.raises(UpstreamError):
        normalize_image_url(url)


def test_sniff_image_type():
    assert sniff_image_type(b"\xff\xd8\xff\xe0" + b"0" * 20) == "image/jpeg"
    assert sniff_image_type(b"\x89PNG\r\n\x1a\n" + b"0" * 20) == "image/png"
    assert sniff_image_type(b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 20) == "image/webp"
    assert sniff_image_type(b"<html>blocked</html>") is None
    assert sniff_image_type(b"\xff\xd8\xff") is None
