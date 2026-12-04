"""스키마 마이그레이션: `server/migrations/NNNN_이름.sql`을 번호 순으로 적용한다.

- 적용한 마지막 번호는 `PRAGMA user_version`에 둔다.
- 파일 하나를 트랜잭션 하나로 적용하고, `user_version`도 같은 트랜잭션에서 올린다.
  중간에 실패하면 그 파일의 변경과 번호가 함께 되돌아간다.
- 파일 안에는 BEGIN·COMMIT을 쓰지 않는다. 트랜잭션은 실행기가 연다.
- 이미 적용한 파일은 고치지 않는다. 바꿀 것이 있으면 다음 번호의 파일을 더한다.
"""

import logging
import re
import sqlite3
from pathlib import Path

from app.db import write_transaction

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

_FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    """마이그레이션 파일 구성이 잘못되었거나 DB가 코드보다 새 버전일 때."""


def find_migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    """마이그레이션 파일을 번호 순으로 돌려준다. 번호는 1부터 빠짐없이 이어져야 한다."""
    found: list[tuple[int, Path]] = []
    for path in directory.iterdir():
        if path.suffix != ".sql":
            continue
        match = _FILE_NAME.match(path.name)
        if match is None:
            raise MigrationError(f"마이그레이션 파일 이름 형식이 아닙니다: {path.name}")
        found.append((int(match.group(1)), path))
    found.sort()
    numbers = [number for number, _ in found]
    if numbers != list(range(1, len(found) + 1)):
        raise MigrationError(f"마이그레이션 번호가 1부터 이어지지 않습니다: {numbers}")
    return found


def current_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn: sqlite3.Connection, directory: Path = MIGRATIONS_DIR) -> int:
    """아직 적용하지 않은 파일을 적용하고 적용 후 버전을 돌려준다. 여러 번 불러도 결과가 같다."""
    files = find_migrations(directory)
    latest = len(files)
    version = current_version(conn)
    if version > latest:
        raise MigrationError(
            f"DB 스키마 버전({version})이 코드가 아는 최신 버전({latest})보다 높습니다."
        )
    for number, path in files[version:]:
        script = path.read_text(encoding="utf-8")
        with write_transaction(conn):
            # autocommit=True 연결에서 executescript는 COMMIT을 끼워 넣지 않으므로
            # 스크립트 전체가 위의 BEGIN IMMEDIATE 트랜잭션 안에서 실행된다.
            conn.executescript(script)
            # PRAGMA는 매개변수를 받지 않는다. number는 파일 이름에서 뽑은 정수다.
            conn.execute(f"PRAGMA user_version = {number:d}")
        logger.info("마이그레이션 적용: %s", path.name)
    return current_version(conn)
