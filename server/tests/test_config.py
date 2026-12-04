from pathlib import Path

import pytest
from pydantic import ValidationError

from app.codes import new_token
from app.config import SERVER_DIR, Settings

SETTING_NAMES = ("OWNER_SECRET", "DB_PATH", "HOST", "PORT", "LOG_LEVEL")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # 개발자 셸의 환경 변수가 테스트 결과를 바꾸지 않게 지운다.
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_missing_owner_secret_refuses_start() -> None:
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)
    assert "OWNER_SECRET" in str(excinfo.value)


def test_short_owner_secret_is_rejected_without_echoing_it() -> None:
    short = "too-short-secret-value"
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, owner_secret=short)
    assert short not in str(excinfo.value)
    # errors()는 기본으로 입력값을 담으므로 출력할 때는 include_input=False로 읽는다
    # (app/__main__.py).
    assert short not in repr(excinfo.value.errors(include_input=False))


def test_secret_is_masked_in_repr() -> None:
    secret = new_token()
    settings = Settings(_env_file=None, owner_secret=secret)
    assert secret not in repr(settings)
    assert settings.owner_secret.get_secret_value() == secret


def test_defaults_and_relative_db_path() -> None:
    settings = Settings(_env_file=None, owner_secret=new_token())
    assert settings.db_path == SERVER_DIR / "data" / "forest-talk.db"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.log_level == "INFO"


def test_reads_env_file_and_ignores_empty_values(tmp_path: Path) -> None:
    secret = new_token()
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"OWNER_SECRET={secret}\nDB_PATH=\nPORT=\nLOG_LEVEL=debug\n", encoding="utf-8"
    )
    settings = Settings(_env_file=env_file)
    assert settings.owner_secret.get_secret_value() == secret
    assert settings.db_path == SERVER_DIR / "data" / "forest-talk.db"
    assert settings.port == 8000
    assert settings.log_level == "DEBUG"


def test_environment_overrides_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"OWNER_SECRET={new_token()}\nDB_PATH=from-file.db\n", encoding="utf-8")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "from-env.db"))
    settings = Settings(_env_file=env_file)
    assert settings.db_path == tmp_path / "from-env.db"
