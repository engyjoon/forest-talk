"""로그: 표준 logging으로 stdout에 남긴다.

로그에 IP, 질문·답변 원문, 토큰을 남기지 않는다(docs/architecture.md "개발 환경과 규칙").
- Uvicorn 접속 로그(`uvicorn.access`)는 요청마다 클라이언트 IP와 쿼리 문자열이 붙은 주소를
  남기므로 끈다. `python -m app`은 `access_log=False`로 실행하고, `uvicorn` 명령으로 직접
  띄운 경우에도 `configure_logging()`이 로거를 꺼서 두 겹으로 막는다.
- 요청 정보가 필요하면 각 엔드포인트가 내용 없이 필요한 값만 직접 남긴다.
"""

import logging
import logging.config
from typing import Any

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

ACCESS_LOGGER = "uvicorn.access"


def log_config(level: str) -> dict[str, Any]:
    """`logging.config.dictConfig`와 `uvicorn.run(log_config=...)`에 같이 쓰는 설정."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"default": {"format": _FORMAT}},
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "stream": "ext://sys.stdout",
            }
        },
        "root": {"handlers": ["stdout"], "level": level},
        "loggers": {
            # Uvicorn 로거는 자기 핸들러 없이 root로 올려 보낸다.
            "uvicorn": {"handlers": [], "level": level, "propagate": True},
            "uvicorn.error": {"handlers": [], "level": level, "propagate": True},
            ACCESS_LOGGER: {"handlers": [], "level": "CRITICAL", "propagate": False},
        },
    }


def configure_logging(level: str) -> None:
    logging.config.dictConfig(log_config(level))
    disable_access_log()


def disable_access_log() -> None:
    access = logging.getLogger(ACCESS_LOGGER)
    access.handlers.clear()
    access.propagate = False
    access.disabled = True
