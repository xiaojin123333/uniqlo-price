"""python -m app：直接按 .env / 环境变量启动服务。"""

from __future__ import annotations

import logging

import uvicorn

from .config import load_settings


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    # httpx 默认会把每个上游请求都以 INFO 打印，自用部署没必要刷屏。
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    settings = load_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level="info",
        access_log=True,
        workers=1,
    )


if __name__ == "__main__":
    main()
