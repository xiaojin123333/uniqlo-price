from __future__ import annotations

import copy

from fastapi.testclient import TestClient

from app.config import BASE_DIR, Settings
from app.main import create_app
from app.uniqlo import ProductNotFound, UpstreamError
from tests.helpers import detail_payload, search_fixture

VALID_IMAGE = "https://www.uniqlo.cn/hmall/test/u0000000073852/main/first/561/1.jpg"
API_HEADERS = {"X-Requested-With": "uq-price"}


class FakeUpstream:
    def __init__(self):
        self.payload = detail_payload()
        self.raw_item = search_fixture()["resp"][1][0]
        self.calls = {"search": 0, "product": 0, "image": 0}
        self.fail_product = False
        self.closed = False

    async def search(self, query, page=1, page_size=20):
        self.calls["search"] += 1
        return [self.raw_item], 1

    async def fetch_product(self, product_id):
        self.calls["product"] += 1
        if self.fail_product:
            raise UpstreamError("优衣库官网暂时无法访问（模拟断网），请稍后重试")
        if product_id != self.payload["product"]["product_id"]:
            raise ProductNotFound("没有找到这件商品，可能已下架或货号有误")
        return copy.deepcopy(self.payload)

    async def fetch_image(self, url):
        self.calls["image"] += 1
        return b"\xff\xd8\xff\xe0" + b"0123456789" * 12, "image/jpeg"

    async def aclose(self):
        self.closed = True


def make_settings(tmp_path, **overrides):
    base = dict(
        base_dir=BASE_DIR,
        data_dir=tmp_path / "data",
        scheduler_enabled=False,
        watchlist_refresh_cooldown=0,
        deals_refresh_cooldown=0,
    )
    base.update(overrides)
    return Settings(**base)


def test_full_api_flow_with_mock_upstream(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)

    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["ok"] is True

        # 搜索：六位货号精确匹配并标记关注状态
        res = client.get("/api/search", params={"q": "486819"})
        assert res.status_code == 200
        data = res.json()
        assert data["exact"] is True
        assert data["total"] == 1
        assert data["items"][0]["code"] == "486819"
        assert data["items"][0]["followed"] is False
        assert fake.calls["search"] == 1

        assert client.get("/api/search", params={"q": "   "}).status_code == 400
        assert client.get("/api/search", params={"q": "x" * 61}).status_code == 400

        # 首次详情：真实合并价格 / 尺码 / 库存，并写入第一条价位记录
        res = client.get("/api/products/u0000000074907")
        assert res.status_code == 200
        detail = res.json()
        assert detail["stale"] is False
        assert detail["product"]["code"] == "487517"
        assert detail["product"]["price"] == 249
        assert detail["product"]["discount"] == 0.62
        assert detail["product"]["following"] is False
        assert detail["product"]["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000074907"
        assert len(detail["colors"]) == 3
        assert detail["stock_summary"]["available_skus"] == 20
        assert len(detail["history"]) == 1
        assert detail["stats"]["lowest_price"] == 249
        assert detail["stats"]["trend"] == "new"
        assert detail["stats"]["snapshot_count"] == 1
        assert fake.calls["product"] == 1

        # 不存在的商品返回 404
        missing = client.get("/api/products/u0000000000000")
        assert missing.status_code == 404
        assert "没有找到" in missing.json()["detail"]

        # 关注：服务端重新抓一次最新详情，然后加入关注清单
        res = client.post("/api/watchlist/u0000000074907", headers=API_HEADERS)
        assert res.status_code == 200
        assert res.json() == {"following": True, "product_id": "u0000000074907", "following_count": 1}
        # 1 次首次详情 + 1 次不存在商品查询 + 1 次关注时刷新
        assert fake.calls["product"] == 3

        # 再次搜索时，同一商品应显示已关注
        res = client.get("/api/search", params={"q": "486819"})
        detail2 = client.get("/api/products/u0000000074907").json()
        assert detail2["product"]["following"] is True
        res = client.get("/api/watchlist")
        assert res.status_code == 200
        watch = res.json()
        assert watch["count"] == 1
        item = watch["items"][0]
        assert item["code"] == "487517"
        assert item["price"] == 249
        assert item["product_url"] == "https://www.uniqlo.cn/product-detail.html?productCode=u0000000074907"
        assert item["stock"]["label"] == "部分有货"
        assert item["stock"]["available_skus"] == 20
        assert item["stats"]["trend"] == "new"

        status = client.get("/api/status").json()
        assert status["watchlist_count"] == 1
        assert status["in_stock_count"] == 1
        assert status["snapshot_count"] == 1
        assert status["last_refresh"] is None

        # 手动刷新全部关注
        res = client.post("/api/watchlist/refresh", headers=API_HEADERS)
        assert res.status_code == 200
        result = res.json()
        assert result["total"] == 1
        assert result["succeeded"] == 1
        assert result["failed"] == 0
        assert result["errors"] == []
        status = client.get("/api/status").json()
        assert status["last_refresh"]["trigger"] == "manual"
        assert status["last_refresh"]["succeeded"] == 1
        assert status["snapshot_count"] == 1  # 价格没变，不重复写记录
        assert status["next_refresh_at"] is not None

        # 官网断网：详情返回上次成功保存的缓存并标记 stale
        fake.fail_product = True
        res = client.get("/api/products/u0000000074907")
        assert res.status_code == 200
        stale = res.json()
        assert stale["stale"] is True
        assert "模拟断网" in stale["warning"]
        assert stale["product"]["price"] == 249
        assert len(stale["colors"]) == 3
        assert len(stale["history"]) == 1

        # 从没成功抓过的商品断网时返回 502
        res = client.get("/api/products/u0000000099999")
        assert res.status_code == 502
        fake.fail_product = False

        # 商品图代理：首次抓取后缓存，第二次不再请求上游
        img = client.get("/api/image", params={"url": VALID_IMAGE})
        assert img.status_code == 200
        assert img.headers["content-type"] == "image/jpeg"
        assert img.headers["cache-control"].startswith("public, max-age=")
        assert img.content[:3] == b"\xff\xd8\xff"
        assert fake.calls["image"] == 1
        img2 = client.get("/api/image", params={"url": VALID_IMAGE + "?foo=bar"})
        assert img2.status_code == 200
        assert fake.calls["image"] == 1

        # 图片代理不允许任意 URL（防 SSRF）
        for bad in [
            "http://www.uniqlo.cn/hmall/test/a/1.jpg",
            "https://evil.example/hmall/test/a/1.jpg",
            "https://www.uniqlo.cn/data/secret.json",
            "",
        ]:
            bad_res = client.get("/api/image", params={"url": bad})
            assert bad_res.status_code == 404

        # 取消关注：历史价位记录保留
        res = client.delete("/api/watchlist/u0000000074907", headers=API_HEADERS)
        assert res.status_code == 200
        assert res.json()["following"] is False
        assert res.json()["following_count"] == 0
        assert client.get("/api/watchlist").json()["items"] == []
        assert client.get("/api/status").json()["snapshot_count"] == 1
        detail3 = client.get("/api/products/u0000000074907").json()
        assert detail3["product"]["following"] is False
        assert len(detail3["history"]) == 1

    assert fake.closed is True


def test_access_password_protects_everything_but_health(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path, access_password="1760"), upstream=fake)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        res = client.get("/api/status")
        assert res.status_code == 401
        assert res.json()["detail"] == "需要登录"
        assert "www-authenticate" not in res.headers
        # 未登录访问页面会跳到本站自己的登录页，不再弹浏览器用户名密码框。
        page = client.get("/", follow_redirects=False)
        assert page.status_code == 303
        assert page.headers["location"] == "/login"
        login_page = client.get("/login")
        assert login_page.status_code == 200
        assert 'name="password"' in login_page.text
        assert 'name="username"' not in login_page.text
        assert 'type="password"' in login_page.text

        # 旧式 Basic 认证头不再生效。
        old_style = client.get(
            "/api/status", headers={"Authorization": "Basic YW55OjE3NjA="}
        )
        assert old_style.status_code == 401
        # 密码错误不设置登录 Cookie。
        wrong = client.post("/login", data={"password": "0000"}, follow_redirects=False)
        assert wrong.status_code == 401
        assert "密码不正确" in wrong.text
        assert "uq_session" not in client.cookies

        # 只输入密码即可登录，成功后写入 HttpOnly Cookie 并跳回首页。
        ok_login = client.post("/login", data={"password": "1760"}, follow_redirects=False)
        assert ok_login.status_code == 303
        assert ok_login.headers["location"] == "/"
        set_cookie = ok_login.headers["set-cookie"].lower()
        assert "uq_session=" in set_cookie
        assert "httponly" in set_cookie
        assert "samesite=lax" in set_cookie
        assert client.get("/api/status").status_code == 200
        assert client.get("/").status_code == 200

        # Cookie 缺失或伪造时重新要求登录。
        good_cookie = client.cookies.get("uq_session")
        assert good_cookie
        client.cookies.clear()
        client.cookies.set("uq_session", "forged")
        assert client.get("/api/status").status_code == 401
        client.cookies.clear()
        assert client.get("/api/status").status_code == 401


def test_login_temporarily_locks_after_repeated_wrong_passwords(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path, access_password="1760"), upstream=fake)
    with TestClient(app) as client:
        for _ in range(4):
            res = client.post("/login", data={"password": "0000"}, follow_redirects=False)
            assert res.status_code == 401
        fifth = client.post("/login", data={"password": "0000"}, follow_redirects=False)
        assert fifth.status_code == 429
        assert fifth.headers["retry-after"] == "60"
        assert "连续输错 5 次" in fifth.text
        # 冷却期间即使密码正确也不放行，且不会设置 Cookie。
        blocked = client.post("/login", data={"password": "1760"}, follow_redirects=False)
        assert blocked.status_code == 429
        assert "尝试次数太多" in blocked.text
        assert "uq_session" not in client.cookies


def test_login_oversized_body_is_rejected_without_counting_as_password_attempt(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path, access_password="1760"), upstream=fake)
    with TestClient(app) as client:
        oversized = client.post(
            "/login",
            content=b"password=" + b"x" * 5000,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            follow_redirects=False,
        )
        assert oversized.status_code == 413
        assert "请求内容过大" in oversized.text
        assert "set-cookie" not in oversized.headers
        # 超大请求在读取阶段被截断，不会占用正常密码的尝试次数。
        ok = client.post("/login", data={"password": "1760"}, follow_redirects=False)
        assert ok.status_code == 303
        assert ok.headers["location"] == "/"


def test_login_lock_is_scoped_to_client_ip(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path, access_password="1760"), upstream=fake)
    with TestClient(app, client=("203.0.113.10", 50000)) as attacker:
        for _ in range(4):
            assert (
                attacker.post(
                    "/login", data={"password": "0000"}, follow_redirects=False
                ).status_code
                == 401
            )
        assert (
            attacker.post(
                "/login", data={"password": "0000"}, follow_redirects=False
            ).status_code
            == 429
        )
        # 这个来源 IP 被冷却，但不会波及其他地址。
        assert (
            attacker.post(
                "/login", data={"password": "1760"}, follow_redirects=False
            ).status_code
            == 429
        )
    with TestClient(app, client=("198.51.100.20", 50000)) as owner:
        ok = owner.post("/login", data={"password": "1760"}, follow_redirects=False)
        assert ok.status_code == 303
        assert ok.headers["location"] == "/"
        assert "uq_session=" in ok.headers["set-cookie"]


def test_security_headers_and_cache_headers(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path), upstream=fake)
    with TestClient(app) as client:
        res = client.get("/api/status")
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "DENY"
        assert "default-src 'self'" in res.headers["content-security-policy"]
        assert "img-src 'self' data:" in res.headers["content-security-policy"]
        assert res.headers["cache-control"] == "no-store"
        index = client.get("/")
        assert index.status_code == 200
        assert "优衣查价" in index.text


def test_mutating_api_requires_csrf_header_and_manual_cooldown(tmp_path):
    fake = FakeUpstream()
    app = create_app(make_settings(tmp_path, watchlist_refresh_cooldown=60), upstream=fake)
    with TestClient(app) as client:
        # 普通跨站表单/脚本不带自定义头，也不能伪造同源 Origin。
        bare = client.post("/api/watchlist/refresh")
        assert bare.status_code == 403
        assert "请求校验失败" in bare.json()["detail"]
        cross_site = client.post(
            "/api/watchlist/refresh", headers={"Origin": "http://evil.example"}
        )
        assert cross_site.status_code == 403
        # 正常前端带 X-Requested-With 请求头可以执行。
        ok = client.post("/api/watchlist/refresh", headers=API_HEADERS)
        assert ok.status_code == 200
        assert ok.json()["trigger"] == "manual"
        # 冷却期内连点或脚本重复调用被挡住，并告诉客户端多久后可重试。
        again = client.post("/api/watchlist/refresh", headers=API_HEADERS)
        assert again.status_code == 429
        assert "秒后再试" in again.json()["detail"]
        assert int(again.headers["retry-after"]) >= 1
        # 被挡住的请求没有触发新的刷新任务。
        status = client.get("/api/status").json()
        assert status["last_refresh"]["trigger"] == "manual"
        assert status["last_refresh"]["total"] == 0
