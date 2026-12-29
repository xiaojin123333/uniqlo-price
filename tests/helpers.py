"""测试共用的夹具加载与上游响应构造函数。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from app.uniqlo import normalize_product_detail

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> Dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def search_fixture() -> Dict[str, Any]:
    return load_fixture("search_486819.json")


def detail_payload(product_id: str = "u0000000074907") -> Dict[str, Any]:
    return normalize_product_detail(
        load_fixture("detail_487517.json"),
        load_fixture("static_487517.json"),
        load_fixture("stock_487517.json"),
        product_id,
    )
