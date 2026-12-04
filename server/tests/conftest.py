"""테스트 공용 준비물.

테스트는 저장소의 `.env`를 읽지 않고, 비밀값과 DB 파일은 테스트마다 새로 만든다.
"""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import migrations
from app.codes import new_token
from app.config import Settings
from app.db import Database, connect
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        db_path=tmp_path / "forest-talk.db",
        owner_secret=new_token(),
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    # with 블록 안에서 앱의 lifespan(DB 열기·마이그레이션)이 실행된다.
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(tmp_path / "forest-talk.db")
    database.open()
    yield database
    database.close()


@pytest.fixture
def conn(db: Database) -> Iterator[sqlite3.Connection]:
    """마이그레이션을 마친 DB에 `connect()`로 연 연결."""
    connection = connect(db.path)
    yield connection
    connection.close()


@pytest.fixture
def migrated_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """`Database` 없이 연결에 마이그레이션만 적용한 것."""
    connection = connect(tmp_path / "plain.db")
    migrations.migrate(connection)
    yield connection
    connection.close()
