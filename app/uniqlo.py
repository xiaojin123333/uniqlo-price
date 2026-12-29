"""优衣库中国官网公开接口客户端与数据归一化。

这里只使用浏览器访问 www.uniqlo.cn 时公开调用的接口：
  * 搜索：POST /p/hmall-sc-service/search/searchWithDescriptionAndConditions/zh_CN
  * 商品实时价格：GET /p/product/i/product/spu/pc/query/{productId}/zh_CN
  * 线上库存：POST /p/stock/stock/query/zh_CN
  * 商品静态资料（颜色、尺码、SKU 映射）：GET /data/products/spu/zh_CN/{productId}.json

不登录账号、不访问购物车、不提交订单。
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse

import httpx

logger = logging.getLogger(__name__)

WEB_BASE = "https://www.uniqlo.cn"
API_BASE = "https://d.uniqlo.cn/p"
SEARCH_PATH = "/hmall-sc-service/search/searchWithDescriptionAndConditions/zh_CN"
STOCK_PATH = "/stock/stock/query/zh_CN"
PRODUCT_PATH = "/product/i/product/spu/pc/query/{product_id}/zh_CN"
STATIC_PATH = "/data/products/spu/zh_CN/{product_id}.json"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

LABEL_TEXT: Dict[str, str] = {
    "time_doptimal": "限时特优",
    "concessional_rate": "超值精选",
    "new_product": "新品",
    "multi_buy": "组合购",
    "limited_offer": "限时特优",
    "new_arrival": "新品",
}

# 限量折扣标签的优先级：同时存在多个标签时展示最有价格意义的那个。
_LABEL_PRIORITY = ("time_doptimal", "concessional_rate", "limited_offer", "multi_buy", "new_product", "new_arrival")
_PRODUCT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
_SIZE_ORDER = {
    "XXS": 0,
    "XS": 1,
    "S": 2,
    "M": 3,
    "L": 4,
    "XL": 5,
    "XXL": 6,
    "2XL": 6,
    "3XL": 7,
    "4XL": 8,
    "5XL": 9,
}


class UpstreamError(Exception):
    """上游官网异常，对用户展示友好的中文消息。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ProductNotFound(UpstreamError):
    """商品不存在或已下架。"""


def normalize_image_url(url: Any) -> str:
    """只允许代理优衣库官网的商品图路径，避免服务端请求被当成任意 SSRF 入口。"""
    text = _text(url)
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host != "www.uniqlo.cn":
        raise UpstreamError("图片地址无效")
    path = parsed.path or ""
    decoded_path = unquote(path)
    if (
        not decoded_path.startswith("/hmall/test/")
        or ".." in decoded_path
        or "\\" in decoded_path
        or "\x00" in decoded_path
    ):
        raise UpstreamError("图片地址无效")
    if not re.search(r"\.(?:jpe?g|png|webp)$", decoded_path, re.I):
        raise UpstreamError("图片地址无效")
    return WEB_BASE + path


def sniff_image_type(data: bytes) -> Optional[str]:
    if not data or len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    if number.is_integer():
        return int(number)
    return round(number, 2)


def _to_epoch_seconds(value: Any) -> Optional[int]:
    number = _num(value)
    if number is None or number <= 0:
        return None
    number = int(number)
    if number > 100_000_000_000:  # 毫秒时间戳
        number //= 1000
    return number


def discount_ratio(price: Any, origin_price: Any) -> Optional[float]:
    current = _num(price)
    origin = _num(origin_price)
    if current is None or origin is None or origin <= 0 or current >= origin:
        return None
    return round(float(current) / float(origin), 2)


def _pick_label(raw: Dict[str, Any], static_summary: Optional[Dict[str, Any]] = None) -> str:
    """从接口字段和 identity 列表中确定商品当前促销标签。"""
    static_summary = static_summary or {}
    candidates: List[str] = []
    for value in (raw.get("label"), static_summary.get("label")):
        text = _text(value)
        if text:
            candidates.append(text)
    for source in (raw.get("identity") or [], static_summary.get("identity") or []):
        if isinstance(source, list):
            candidates.extend(_text(item) for item in source if _text(item))
    for label in _LABEL_PRIORITY:
        if label in candidates:
            return label
    for label in candidates:
        if label in LABEL_TEXT:
            return label
    if _text(static_summary.get("isTimeDoptimal")).upper() == "Y":
        return "time_doptimal"
    if _text(static_summary.get("isNew")).upper() == "Y":
        return "new_product"
    return ""


def _image_url(main_pic: Any, product_id: str) -> str:
    path = _text(main_pic)
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if path.startswith("/"):
        return WEB_BASE + path
    # 官网商品主图的固定路径；搜索接口会直接给出 mainPic，这里是按商品 ID 的兜底。
    return f"{WEB_BASE}/hmall/test/{product_id}/main/first/561/1.jpg"


def product_url(product_code: str) -> str:
    """官网详情页参数是内部 productCode（u0000000074907），不是 6 位货号。"""
    return f"{WEB_BASE}/product-detail.html?productCode={product_code}"


def stock_label(stock: int, enabled: bool) -> str:
    if not enabled:
        return "不可售"
    if stock <= 0:
        return "无货"
    if stock == 1:
        return "仅剩1件"
    if stock < 6:
        return f"仅剩{stock}件"
    return "有货"


def _size_sort_key(size: str) -> Tuple[int, float, str]:
    text = _text(size).upper()
    if text in _SIZE_ORDER:
        return (0, float(_SIZE_ORDER[text]), text)
    match = re.match(r"^(\d+(?:\.\d+)?)", text)
    if match:
        return (1, float(match.group(1)), text)
    return (2, 0.0, text)


def normalize_search_item(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """把官网搜索结果转换为前端使用的精简结构。"""
    if not isinstance(raw, dict):
        return None
    product_id = _text(raw.get("productCode"))
    code = _text(raw.get("code"))
    if not product_id or not code:
        return None
    price = _num(raw.get("minPrice"))
    if price is None or price <= 0:
        for key in ("maxPrice", "minVaryPrice", "maxVaryPrice", "originPrice"):
            price = _num(raw.get(key))
            if price:
                break
    origin_price = _num(raw.get("originPrice"))
    if not origin_price or origin_price <= 0:
        origin_price = price
    if price is None:
        price = origin_price or 0
    label = _pick_label(raw)
    name = _text(raw.get("name4zhCN")) or _text(raw.get("name"))
    return {
        "product_id": product_id,
        "code": code,
        "name": name,
        "full_name": _text(raw.get("productName4zhCN")) or name,
        "gender": _text(raw.get("gender4zhCN")) or _text(raw.get("sex")),
        "season": _text(raw.get("season4zhCN")) or _text(raw.get("season")),
        "price": price,
        "origin_price": origin_price,
        "discount": discount_ratio(price, origin_price),
        "label": label,
        "status_label": LABEL_TEXT.get(label, ""),
        "is_new": label in ("new_product", "new_arrival"),
        "promo_begin": _to_epoch_seconds(raw.get("timeLimitedBegin")),
        "promo_end": _to_epoch_seconds(raw.get("timeLimitedEnd")),
        "image_url": _image_url(raw.get("mainPic"), product_id),
        "product_url": product_url(product_id),
    }


def normalize_product_detail(
    detail_json: Dict[str, Any],
    static_json: Dict[str, Any],
    stock_json: Dict[str, Any],
    product_id: str,
) -> Dict[str, Any]:
    """合并实时详情、静态 SKU 资料和实时库存，生成完整商品数据。"""
    try:
        detail = detail_json["resp"][0]
        if not isinstance(detail, dict):
            raise TypeError("detail is not dict")
    except (KeyError, IndexError, TypeError) as exc:
        raise ProductNotFound("没有找到这件商品，可能已下架或货号有误") from exc

    if not isinstance(static_json, dict):
        raise UpstreamError("官网商品资料格式异常，请稍后重试")
    if not isinstance(stock_json, dict):
        raise UpstreamError("官网库存数据格式异常，请稍后重试")

    detail_summary = detail.get("summary") or {}
    static_summary = static_json.get("summary") or {}
    if not isinstance(detail_summary, dict) or not isinstance(static_summary, dict):
        raise UpstreamError("官网商品资料格式异常，请稍后重试")

    detail_rows = detail.get("rows") or []
    static_rows = static_json.get("rows") or []
    if not isinstance(detail_rows, list) or not isinstance(static_rows, list) or not static_rows:
        raise UpstreamError("官网商品资料缺少颜色尺码信息，请稍后重试")

    stock_resp = stock_json.get("resp")
    if not isinstance(stock_resp, list) or not stock_resp or not isinstance(stock_resp[0], dict):
        raise UpstreamError("官网库存数据暂时不可用，请稍后重试")
    stock_entry = stock_resp[0]
    stock_map: Dict[str, Any] = {}
    for key in ("skuStocks", "expressSkuStocks", "realTotalStock", "totalStock"):
        candidate = stock_entry.get(key)
        if isinstance(candidate, dict) and candidate:
            stock_map = candidate
            break

    price = _num(detail_summary.get("minPrice"))
    if price is None or price <= 0:
        price = _num(static_summary.get("minVaryPrice")) or _num(static_summary.get("originPrice")) or 0
    max_price = _num(detail_summary.get("maxPrice")) or price
    origin_price = _num(detail_summary.get("originPrice")) or _num(static_summary.get("originPrice")) or price
    if origin_price and price and origin_price < price:
        origin_price = price

    code = _text(static_summary.get("code")) or _text(detail_summary.get("code"))
    if not code:
        code = _text(static_summary.get("oms_productCode"))[:6]
    name = _text(detail_summary.get("name")) or _text(static_summary.get("name"))
    full_name = _text(static_summary.get("fullName")) or (f"{name} {code}".strip())
    label = _pick_label(detail_summary, static_summary)
    promo_begin = _to_epoch_seconds(
        detail_summary.get("timeLimitedBegin") or static_summary.get("timeLimitedBegin")
    )
    promo_end = _to_epoch_seconds(detail_summary.get("timeLimitedEnd") or static_summary.get("timeLimitedEnd"))
    is_new = label in ("new_product", "new_arrival") or _text(static_summary.get("isNew")).upper() == "Y"
    tags = _text(static_summary.get("asLabel"))[:500]

    api_rows: Dict[str, Dict[str, Any]] = {}
    for row in detail_rows:
        if isinstance(row, dict) and _text(row.get("productId")):
            api_rows[_text(row.get("productId"))] = row

    skus: List[Dict[str, Any]] = []
    seen_skus = set()
    for row in static_rows:
        if not isinstance(row, dict):
            continue
        sku_product_id = _text(row.get("productId"))
        if not sku_product_id or sku_product_id in seen_skus:
            continue
        seen_skus.add(sku_product_id)
        api_row = api_rows.get(sku_product_id, {})

        sku_price = _num(api_row.get("price"))
        if sku_price is None:
            sku_price = _num(row.get("varyPrice")) or price
        enabled = _text(api_row.get("enabledFlag") or row.get("enabledFlag") or "Y").upper() == "Y"
        raw_stock = _num(stock_map.get(sku_product_id))
        stock = int(raw_stock) if raw_stock is not None else 0
        if stock < 0:
            stock = 0
        in_stock = bool(enabled and stock > 0)
        size = _text(row.get("sizeText")) or _text(row.get("size"))
        color_no = _text(row.get("colorNo"))
        color_name = _text(row.get("style"))
        style_text = _text(row.get("styleText")) or color_name or color_no
        skus.append(
            {
                "product_id": sku_product_id,
                "sku_id": api_row.get("skuId") or row.get("skuId"),
                "oms_sku_code": _text(api_row.get("omsSkuCode") or row.get("omsSkuCode")),
                "size": size,
                "color_no": color_no,
                "color_name": color_name,
                "style_text": style_text,
                "price": sku_price,
                "enabled": enabled,
                "stock": stock,
                "in_stock": in_stock,
                "stock_label": stock_label(stock, enabled),
            }
        )

    if not skus:
        raise UpstreamError("官网商品资料没有可用的尺码信息，请稍后重试")

    colors: List[Dict[str, Any]] = []
    color_index: Dict[str, Dict[str, Any]] = {}
    for sku in skus:
        key = sku["color_no"] or sku["style_text"] or "_"
        group = color_index.get(key)
        if group is None:
            group = {
                "color_no": sku["color_no"],
                "color_name": sku["color_name"],
                "style_text": sku["style_text"],
                "sizes": [],
            }
            color_index[key] = group
            colors.append(group)
        group["sizes"].append(sku)
    for group in colors:
        group["sizes"].sort(key=lambda item: _size_sort_key(item["size"]))

    enabled_skus = [sku for sku in skus if sku["enabled"]]
    total_skus = len(enabled_skus)
    available_skus = sum(1 for sku in enabled_skus if sku["in_stock"])
    total_stock = sum(int(sku["stock"]) for sku in enabled_skus if sku["in_stock"])
    has_stock = available_skus > 0

    product = {
        "product_id": product_id,
        "code": code,
        "name": name,
        "full_name": full_name,
        "gender": _text(static_summary.get("sex")) or _text(static_summary.get("gDeptValue")),
        "season": _text(static_summary.get("listYearSeason")),
        "price": price,
        "max_price": max_price,
        "origin_price": origin_price,
        "discount": discount_ratio(price, origin_price),
        "label": label,
        "status_label": LABEL_TEXT.get(label, ""),
        "promo_begin": promo_begin,
        "promo_end": promo_end,
        "is_new": is_new,
        "tags": tags,
        "image_url": _image_url("", product_id),
        "product_url": product_url(product_id),
    }
    return {
        "product": product,
        "skus": skus,
        "colors": colors,
        "stock_summary": {
            "has_stock": has_stock,
            "total_skus": total_skus,
            "available_skus": available_skus,
            "total_stock": total_stock,
        },
    }


class UniqloClient:
    """异步访问官网接口；失败时做一次短暂重试。"""

    def __init__(self, timeout: float = 20.0, proxy: Optional[str] = None, transport: Optional[httpx.AsyncBaseTransport] = None):
        client_kwargs: Dict[str, Any] = {
            "timeout": httpx.Timeout(timeout, connect=min(10.0, timeout)),
            "follow_redirects": True,
            # 不读取系统 HTTP(S)_PROXY / ALL_PROXY / NO_PROXY，避免 VPS 上代理环境变量
            # 格式不一致导致客户端初始化失败；需要代理时用 UQ_PROXY 显式指定。
            "trust_env": False,
            "headers": {
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Origin": WEB_BASE,
                "Referer": WEB_BASE + "/",
            },
        }
        if proxy:
            client_kwargs["proxy"] = proxy
        if transport is not None:
            client_kwargs["transport"] = transport
        self._client = httpx.AsyncClient(**client_kwargs)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        url: str,
        json_body: Optional[Dict[str, Any]] = None,
        attempts: int = 2,
    ) -> Dict[str, Any]:
        last_reason = "网络错误"
        for attempt in range(attempts):
            try:
                response = await self._client.request(method, url, json=json_body)
            except httpx.TimeoutException:
                last_reason = "请求超时"
            except httpx.HTTPError as exc:
                last_reason = "网络连接失败"
                logger.warning("请求官网失败：%s (%s)", url, exc.__class__.__name__)
            else:
                if response.status_code == 404:
                    raise ProductNotFound("没有找到这件商品，可能已下架或货号有误")
                if response.status_code in (429, 500, 502, 503, 504):
                    last_reason = f"官网返回 {response.status_code}"
                    logger.warning("请求官网得到状态码 %s：%s", response.status_code, url)
                elif response.status_code >= 400:
                    logger.warning("请求官网得到状态码 %s：%s", response.status_code, url)
                    raise UpstreamError(f"优衣库官网返回异常（{response.status_code}），请稍后重试")
                else:
                    try:
                        data = response.json()
                    except ValueError as exc:
                        raise UpstreamError("优衣库官网返回的数据无法解析，请稍后重试") from exc
                    if not isinstance(data, dict):
                        raise UpstreamError("优衣库官网返回的数据格式异常，请稍后重试")
                    if data.get("success") is False:
                        message = _text(data.get("msg")) or "官网暂未返回有效数据"
                        if "not found" in message.lower() or "不存在" in message:
                            raise ProductNotFound("没有找到这件商品，可能已下架或货号有误")
                        raise UpstreamError("官网暂未返回有效数据，请稍后重试")
                    return data
            if attempt < attempts - 1:
                await asyncio.sleep(0.6 * (attempt + 1))
        raise UpstreamError(f"优衣库官网暂时无法访问（{last_reason}），请稍后重试")

    async def search(self, query: str, page: int = 1, page_size: int = 20) -> Tuple[List[Dict[str, Any]], int]:
        payload: Dict[str, Any] = {
            "url": "/search.html?description=" + query,
            "pageInfo": {"page": page, "pageSize": page_size, "withSideBar": "Y"},
            "belongTo": "pc",
            "rank": "overall",
            "priceRange": {"low": 0, "high": 0},
            "color": [],
            "size": [],
            "season": [],
            "material": [],
            "sex": [],
            "categoryFilter": {},
            "identity": [],
            "insiteDescription": "",
            "exist": [],
            "storeCode": "",
            "productCodeList": [],
            "categoryCode": "",
            "searchFlag": True,
            "description": query,
        }
        data = await self._request("POST", API_BASE + SEARCH_PATH, json_body=payload)
        parts = data.get("resp")
        if not isinstance(parts, list):
            raise UpstreamError("官网搜索返回的数据格式异常，请稍后重试")
        items = parts[1] if len(parts) > 1 and isinstance(parts[1], list) else []
        meta = parts[2] if len(parts) > 2 and isinstance(parts[2], dict) else {}
        total_value = meta.get("productSum")
        try:
            total = int(total_value) if total_value is not None else len(items)
        except (TypeError, ValueError):
            total = len(items)
        return [item for item in items if isinstance(item, dict)], max(total, len(items))

    async def search_by_identity(
        self, identity: str, page: int = 1, page_size: int = 100
    ) -> Tuple[List[Dict[str, Any]], int, int]:
        """按促销身份（time_doptimal / concessional_rate）批量拉取当前折扣商品。"""
        payload: Dict[str, Any] = {
            "url": "/search.html?description=",
            "pageInfo": {"page": page, "pageSize": page_size, "withSideBar": "Y"},
            "belongTo": "pc",
            "rank": "overall",
            "priceRange": {"low": 0, "high": 0},
            "color": [],
            "size": [],
            "season": [],
            "material": [],
            "sex": [],
            "categoryFilter": {},
            "identity": [identity],
            "insiteDescription": "",
            "exist": [],
            "storeCode": "",
            "productCodeList": [],
            "categoryCode": "",
            "searchFlag": True,
            "description": "",
        }
        data = await self._request("POST", API_BASE + SEARCH_PATH, json_body=payload)
        parts = data.get("resp")
        if not isinstance(parts, list):
            raise UpstreamError("官网折扣列表返回格式异常，请稍后重试")
        items = parts[1] if len(parts) > 1 and isinstance(parts[1], list) else []
        meta = parts[2] if len(parts) > 2 and isinstance(parts[2], dict) else {}
        total_value = meta.get("productSum")
        page_size_value = meta.get("pageSize")
        try:
            total = int(total_value) if total_value is not None else len(items)
        except (TypeError, ValueError):
            total = len(items)
        try:
            effective_page_size = int(page_size_value) if page_size_value is not None else page_size
        except (TypeError, ValueError):
            effective_page_size = page_size
        effective_page_size = max(1, effective_page_size)
        return [item for item in items if isinstance(item, dict)], max(total, len(items)), effective_page_size

    async def fetch_product(self, product_id: str) -> Dict[str, Any]:
        if not _PRODUCT_ID_RE.fullmatch(product_id or ""):
            raise ProductNotFound("商品标识无效")
        detail_url = API_BASE + PRODUCT_PATH.format(product_id=product_id)
        static_url = WEB_BASE + STATIC_PATH.format(product_id=product_id)
        stock_url = API_BASE + STOCK_PATH
        results = await asyncio.gather(
            self._request("GET", detail_url),
            self._request("GET", static_url),
            self._request(
                "POST",
                stock_url,
                json_body={"distribution": "EXPRESS", "productCode": product_id, "type": "DETAIL"},
            ),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, ProductNotFound):
                raise result
        for result in results:
            if isinstance(result, asyncio.CancelledError):
                raise result
            if isinstance(result, BaseException):
                logger.warning("获取商品 %s 失败：%s", product_id, result)
                raise UpstreamError("优衣库官网暂时无法访问，请稍后重试") from result
        detail_json, static_json, stock_json = results  # type: ignore[misc]
        return normalize_product_detail(detail_json, static_json, stock_json, product_id)

    async def fetch_image(self, url: str) -> Tuple[bytes, str]:
        """抓取优衣库官网商品图。官网图床会拦截浏览器热链，所以由后端代理并按需缓存。"""
        normalized = normalize_image_url(url)
        last_reason = "网络错误"
        for attempt in range(2):
            try:
                response = await self._client.get(
                    normalized,
                    headers={
                        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                        "Referer": WEB_BASE + "/",
                    },
                )
            except httpx.TimeoutException:
                last_reason = "请求超时"
            except httpx.HTTPError as exc:
                last_reason = "网络连接失败"
                logger.warning("请求商品图失败：%s (%s)", normalized, exc.__class__.__name__)
            else:
                if response.status_code == 200:
                    image_type = sniff_image_type(response.content)
                    if image_type:
                        return response.content, image_type
                    last_reason = "返回内容不是有效图片"
                else:
                    last_reason = f"官网返回 {response.status_code}"
                    if response.status_code not in (429, 500, 502, 503, 504):
                        break
            if attempt == 0:
                await asyncio.sleep(0.4)
        logger.warning("获取商品图失败：%s（%s）", normalized, last_reason)
        raise UpstreamError("商品图片暂时无法加载")
