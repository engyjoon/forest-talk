"""실행: `uv run python -m app` (server/ 폴더에서).

프로세스 1개, 워커 1개로만 실행한다(docs/architecture.md "프로세스 1개 원칙").
접속 로그는 IP가 남으므로 끈다.
"""

import sys

import uvicorn
from pydantic import ValidationError

from app.config import get_settings
from app.logging_config import log_config


def main() -> None:
    # 설정이 잘못되면(OWNER_SECRET 없음 등) 여기서 오류를 내고 서버를 띄우지 않는다.
    try:
        settings = get_settings()
    except ValidationError as exc:
        # 입력값(비밀값)은 빼고 항목 이름과 이유만 출력한다.
        for error in exc.errors(include_input=False):
            name = ".".join(str(part) for part in error["loc"]).upper()
            print(f"설정 오류: {name}: {error['msg']}", file=sys.stderr)
        sys.exit(1)
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        workers=1,
        access_log=False,
        log_config=log_config(settings.log_level),
        server_header=False,
    )


if __name__ == "__main__":
    main()
