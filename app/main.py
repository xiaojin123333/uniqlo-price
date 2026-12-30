"""FastAPI 入口：REST API + 静态前端 + 进程内定时刷新。"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import math
import secrets
import time
from contextlib import asynccontextmanager
from typing import Optional
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings, load_settings
from .db import Database
from .service import PriceService, deals_scheduler_loop, scheduler_loop
from .uniqlo import ProductNotFound, UniqloClient, UpstreamError

logger = logging.getLogger(__name__)
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "uq-price"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
LOGIN_COOKIE = "uq_session"
LOGIN_COOKIE_MAX_AGE = 365 * 24 * 3600
LOGIN_MAX_FAILURES = 5
LOGIN_BASE_LOCK_SECONDS = 60
LOGIN_MAX_LOCK_SECONDS = 900
LOGIN_BODY_MAX_BYTES = 4096
PUBLIC_PATHS = {"/login", "/api/health", "/favicon.svg"}


def _session_token(password: str) -> str:
    """由当前密码派生登录 Cookie；改密码后旧 Cookie 自动失效。"""
    return hmac.new(password.encode("utf-8"), b"uq-price-session-v1", hashlib.sha256).hexdigest()


async def _read_limited_body(request: Request, max_bytes: int) -> Optional[bytes]:
    """先看声明长度，再流式读取并限制总量；超限立即放弃，不把超大请求读进内存。"""
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) < 0 or int(declared) > max_bytes:
                return None
        except ValueError:
            return None
    chunks: list = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def create_app(settings: Optional[Settings] = None, upstream: Optional[UniqloClient] = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        db = Database(settings.db_path)
        db.init_schema()
        client = upstream or UniqloClient(timeout=settings.request_timeout, proxy=settings.proxy)
        service = PriceService(settings, db, client)
        app.state.service = service
        app.state.db = db
        app.state.upstream = client
        scheduler_tasks: list = []
        if settings.scheduler_enabled:
            scheduler_tasks.append(asyncio.create_task(scheduler_loop(service), name="uqprice-scheduler"))
            scheduler_tasks.append(asyncio.create_task(deals_scheduler_loop(service), name="uqprice-deals-scheduler"))
        if service.github_sync.enabled:
            scheduler_tasks.append(asyncio.create_task(service.sync_github_on_startup(), name="uqprice-github-startup-sync"))
        logger.info("优衣查价 %s 已启动，数据文件：%s", __version__, settings.db_path)
        try:
            yield
        finally:
            for task in scheduler_tasks:
                task.cancel()
            for task in scheduler_tasks:
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            await client.aclose()

    app = FastAPI(
        title="优衣查价",
        description="自用优衣库中国官网查价工具",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(GZipMiddleware, minimum_size=800)

    @app.middleware("http")
    async def access_guard_and_headers(request: Request, call_next):
        password = settings.access_password
        if password and request.url.path not in PUBLIC_PATHS:
            supplied_cookie = request.cookies.get(LOGIN_COOKIE, "")
            authorized = bool(supplied_cookie) and secrets.compare_digest(
                supplied_cookie, _session_token(password)
            )
            if not authorized:
                if request.url.path.startswith("/api/"):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "需要登录"},
                        headers={"Cache-Control": "no-store"},
                    )
                return RedirectResponse("/login", status_code=303)

        # 修改类接口必须带前端加的自定义请求头。跨站表单无法设置自定义头，
        # 跨站 fetch 也会先触发预检，而本服务不开放 CORS，从而挡住 CSRF。
        if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
            origin = request.headers.get("origin", "")
            host = request.headers.get("host", "")
            origin_host = origin.split("://", 1)[-1].lower() if "://" in origin else ""
            same_origin = bool(origin_host and host and origin_host == host.lower())
            if request.headers.get(CSRF_HEADER) != CSRF_VALUE and not same_origin:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "请求校验失败，请刷新页面后重试"},
                )

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; "
            "font-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    def service_of(request: Request) -> PriceService:
        return request.app.state.service

    manual_actions: dict = {}

    def trigger_cooldown(action: str, seconds: float) -> int:
        """个人自用站的简单冷却：同一手动操作在冷却期内只允许一次。"""
        now = time.monotonic()
        if seconds > 0:
            last = manual_actions.get(action)
            if last is not None:
                remaining = seconds - (now - last)
                if remaining > 0:
                    return max(1, math.ceil(remaining))
        manual_actions[action] = now
        return 0

    # 每个来源 IP 独立计数、独立冷却，并用自己的异步锁串行处理登录请求，
    # 避免并发慢请求绕过次数限制，也避免别人输错密码把站长一起锁在门外。
    login_states: dict = {}
    login_locks: dict = {}

    def render_login(error_message: str = "", status_code: int = 200, retry_after: int = 0):
        try:
            html = (settings.static_dir / "login.html").read_text(encoding="utf-8")
        except OSError:
            html = "<!doctype html><html><body><!--ERROR--><form method='post' action='/login'><input name='password' type='password' autofocus><button>进入</button></form></body></html>"
        error_html = f'<p class="error" role="alert">{error_message}</p>' if error_message else ""
        headers = {"Cache-Control": "no-store"}
        if retry_after:
            headers["Retry-After"] = str(retry_after)
        return HTMLResponse(
            html.replace("<!--ERROR-->", error_html),
            status_code=status_code,
            headers=headers,
        )

    @app.get("/login")
    async def login_page():
        if not settings.access_password:
            return RedirectResponse("/", status_code=303)
        return render_login()

    @app.post("/login")
    async def login_submit(request: Request):
        password = settings.access_password
        if not password:
            return RedirectResponse("/", status_code=303)
        client_ip = request.client.host if request.client else "unknown"
        lock = login_locks.get(client_ip)
        if lock is None:
            lock = asyncio.Lock()
            login_locks[client_ip] = lock
        async with lock:
            now = time.monotonic()
            state = login_states.get(client_ip)
            if state is None:
                state = {
                    "count": 0,
                    "locked_until": 0.0,
                    "lock_seconds": LOGIN_BASE_LOCK_SECONDS,
                    "last_seen": now,
                }
                login_states[client_ip] = state
            state["last_seen"] = now
            remaining = state["locked_until"] - now
            if remaining > 0:
                wait = max(1, math.ceil(remaining))
                return render_login(f"尝试次数太多，请 {wait} 秒后再试", 429, wait)
            raw = await _read_limited_body(request, LOGIN_BODY_MAX_BYTES)
            if raw is None:
                return render_login("请求内容过大或格式无效", 413)
            try:
                fields = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
            except (UnicodeDecodeError, ValueError):
                fields = {}
            supplied = (fields.get("password") or [""])[0]
            if supplied and secrets.compare_digest(supplied, password):
                state["count"] = 0
                state["locked_until"] = 0.0
                state["lock_seconds"] = LOGIN_BASE_LOCK_SECONDS
                response = RedirectResponse("/", status_code=303)
                response.set_cookie(
                    LOGIN_COOKIE,
                    _session_token(password),
                    max_age=LOGIN_COOKIE_MAX_AGE,
                    httponly=True,
                    samesite="lax",
                    path="/",
                )
                return response
            # 连续输错时逐次延长冷却：60 秒 → 120 秒 → … → 最多 15 分钟。
            state["count"] += 1
            if state["count"] >= LOGIN_MAX_FAILURES:
                lock_seconds = state["lock_seconds"]
                state["count"] = 0
                state["locked_until"] = now + lock_seconds
                state["lock_seconds"] = min(LOGIN_MAX_LOCK_SECONDS, lock_seconds * 2)
                return render_login(
                    f"密码连续输错 {LOGIN_MAX_FAILURES} 次，请 {lock_seconds} 秒后再试",
                    429,
                    lock_seconds,
                )
            return render_login("密码不正确，请重新输入", 401)

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True, "name": "优衣查价", "version": __version__}

    @app.get("/api/status")
    async def status(request: Request) -> dict:
        try:
            return service_of(request).status()
        except Exception:
            logger.exception("读取状态失败")
            raise HTTPException(status_code=500, detail="读取状态失败，请稍后重试")

    @app.get("/api/deals")
    async def deals(request: Request) -> dict:
        try:
            return service_of(request).deals()
        except Exception:
            logger.exception("读取折扣数据失败")
            raise HTTPException(status_code=500, detail="读取折扣数据失败，请稍后重试")

    @app.post("/api/deals/refresh")
    async def refresh_deals(request: Request) -> dict:
        wait = trigger_cooldown("deals", settings.deals_refresh_cooldown)
        if wait:
            raise HTTPException(
                status_code=429,
                detail=f"刚刚已经扫描过，请 {wait} 秒后再试",
                headers={"Retry-After": str(wait)},
            )
        try:
            return await service_of(request).scan_deals(trigger="manual")
        except UpstreamError as exc:
            raise HTTPException(status_code=502, detail=exc.message)
        except Exception:
            logger.exception("折扣扫描失败")
            raise HTTPException(status_code=500, detail="折扣扫描失败，请稍后重试")

    @app.get("/api/search")
    async def search(
        request: Request,
        q: str = Query(default="", max_length=80),
        page: int = Query(default=1, ge=1, le=50),
    ) -> dict:
        service = service_of(request)
        try:
            return await service.search(q, page=page)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=exc.message)
        except UpstreamError as exc:
            logger.warning("搜索失败：%s", exc.message)
            raise HTTPException(status_code=502, detail=exc.message)

    @app.get("/api/watchlist")
    async def watchlist(request: Request) -> dict:
        try:
            return service_of(request).watchlist()
        except Exception:
            logger.exception("读取关注清单失败")
            raise HTTPException(status_code=500, detail="读取关注清单失败，请稍后重试")

    @app.post("/api/watchlist/refresh")
    async def refresh_watchlist(request: Request) -> dict:
        wait = trigger_cooldown("watchlist", settings.watchlist_refresh_cooldown)
        if wait:
            raise HTTPException(
                status_code=429,
                detail=f"刚刚已经刷新过，请 {wait} 秒后再试",
                headers={"Retry-After": str(wait)},
            )
        try:
            return await service_of(request).refresh_watchlist(trigger="manual")
        except Exception:
            logger.exception("刷新关注清单失败")
            raise HTTPException(status_code=500, detail="刷新失败，请稍后重试")

    @app.post("/api/watchlist/{product_id}")
    async def follow_product(request: Request, product_id: str) -> dict:
        try:
            return await service_of(request).follow(product_id)
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=exc.message)
        except UpstreamError as exc:
            raise HTTPException(status_code=502, detail=exc.message)

    @app.delete("/api/watchlist/{product_id}")
    async def unfollow_product(request: Request, product_id: str) -> dict:
        try:
            return service_of(request).unfollow(product_id)
        except Exception:
            logger.exception("取消关注失败")
            raise HTTPException(status_code=500, detail="取消关注失败，请稍后重试")

    @app.get("/api/products/{product_id}")
    async def product_detail(request: Request, product_id: str) -> dict:
        try:
            return await service_of(request).get_product_detail(product_id)
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=exc.message)
        except UpstreamError as exc:
            raise HTTPException(status_code=502, detail=exc.message)
        except Exception:
            logger.exception("读取商品详情失败：%s", product_id)
            raise HTTPException(status_code=500, detail="读取商品详情失败，请稍后重试")

    @app.get("/api/image")
    async def product_image(request: Request, url: str = Query(default="", max_length=500)) -> Response:
        try:
            data, media_type = await service_of(request).get_image(url)
        except UpstreamError as exc:
            raise HTTPException(status_code=404, detail=exc.message)
        except Exception:
            logger.exception("读取商品图片失败")
            raise HTTPException(status_code=502, detail="商品图片暂时无法加载")
        return Response(
            content=data,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=604800"},
        )

    static_dir = settings.static_dir
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
    else:
        logger.warning("静态资源目录不存在：%s", static_dir)

    return app


app = create_app()
