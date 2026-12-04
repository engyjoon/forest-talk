"""설정: 환경 변수와 `server/.env`를 읽는다.

환경 변수가 `.env`보다 우선한다. 운영(Docker)에서는 `.env` 파일 없이 환경 변수로만 넘긴다.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# server/ 폴더. 상대 경로 설정값은 실행 위치(cwd)가 아니라 이 폴더를 기준으로 푼다.
SERVER_DIR = Path(__file__).resolve().parent.parent

# 서버 소유자 비밀값의 최소 길이. secrets.token_urlsafe(32)가 43자를 만든다.
OWNER_SECRET_MIN_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # `DB_PATH=`처럼 값이 빈 항목은 넣지 않은 것으로 보고 기본값을 쓴다.
        env_ignore_empty=True,
        # 기본값도 검증한다. OWNER_SECRET을 아예 넣지 않은 경우도 시작을 거부하기 위해서다.
        validate_default=True,
        # 검증 오류 메시지에 입력값(비밀값)이 찍히지 않게 한다.
        hide_input_in_errors=True,
    )

    # SQLite DB 파일. 상대 경로면 server/ 기준(기본: server/data/forest-talk.db).
    db_path: Path = Path("data/forest-talk.db")

    # 클래스 생성 요청에만 요구하는 서버 소유자 비밀값(M1-1에서 사용). 비어 있으면 시작을 거부한다.
    owner_secret: SecretStr = Field(default=SecretStr(""))

    # `python -m app`으로 실행할 때 쓰는 주소. Docker에서는 0.0.0.0으로 바꾼다.
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    log_level: str = "INFO"

    @field_validator("db_path")
    @classmethod
    def _resolve_db_path(cls, value: Path) -> Path:
        return value if value.is_absolute() else SERVER_DIR / value

    @field_validator("owner_secret")
    @classmethod
    def _check_owner_secret(cls, value: SecretStr) -> SecretStr:
        # 비어 있으면 누구나 클래스를 만들어 AI 비용을 쓸 수 있으므로 기본값 없이 시작을 막는다.
        if len(value.get_secret_value()) < OWNER_SECRET_MIN_LENGTH:
            raise ValueError(
                f"OWNER_SECRET이 비어 있거나 {OWNER_SECRET_MIN_LENGTH}자보다 짧습니다. "
                'python -c "import secrets; print(secrets.token_urlsafe(32))"로 만들어 넣으세요.'
            )
        return value

    @field_validator("log_level")
    @classmethod
    def _check_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("LOG_LEVEL은 DEBUG, INFO, WARNING, ERROR 중 하나입니다.")
        return level


@lru_cache
def get_settings() -> Settings:
    return Settings()
