"""FastAPI 앱 조립.

앱은 `create_app()`으로 만든다(Uvicorn의 `--factory`). 모듈을 가져오는 것만으로 설정을 읽지
않게 해서, 테스트가 설정을 넣어 앱을 만들 수 있고 설정이 잘못되면 시작 단계에서 멈춘다.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.config import Settings, get_settings
from app.db import Database
from app.logging_config import configure_logging, disable_access_log


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    # `python -m app`이나 테스트처럼 이미 로그가 설정돼 있으면 그대로 두고, `uvicorn` 명령으로
    # 직접 띄워 root 로거가 비어 있을 때만 설정한다. 접속 로그는 어느 경우든 끈다.
    if not logging.getLogger().handlers:
        configure_logging(settings.log_level)
    disable_access_log()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 요청을 받기 전이라 이벤트 루프를 잠시 막아도 되므로 동기로 실행한다.
        # 열어 두는 연결이 시작과 종료 모두 같은 스레드에서 다뤄진다.
        db = Database(settings.db_path)
        db.open()
        app.state.db = db
        try:
            yield
        finally:
            db.close()

    app = FastAPI(
        title="Forest Talk",
        lifespan=lifespan,
        # 자동 API 문서는 내보내지 않는다(내부 구조와 버전이 드러나지 않게).
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.include_router(health.router)
    return app
