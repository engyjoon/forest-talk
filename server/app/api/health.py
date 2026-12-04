"""헬스 체크: `GET /api/health`.

DB에 실제로 질의해 스키마 버전이 시작할 때 적용한 버전과 같은지까지 본다.
응답에는 상태만 넣고 버전, 경로, 오류 내용 같은 내부 정보는 넣지 않는다.
"""

import logging
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.db import Database, ping

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/health")
async def health(request: Request) -> JSONResponse:
    db: Database = request.app.state.db
    try:
        version = await db.run(ping)
    except sqlite3.Error as exc:
        # 예외 메시지에는 파일 경로가 섞일 수 있어 종류만 남긴다.
        logger.error("헬스 체크: DB 질의 실패(%s)", type(exc).__name__)
        return _unavailable()
    if version != db.schema_version:
        logger.error("헬스 체크: 스키마 버전 불일치")
        return _unavailable()
    return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})


def _unavailable() -> JSONResponse:
    return JSONResponse(
        {"status": "unavailable"}, status_code=503, headers={"Cache-Control": "no-store"}
    )
