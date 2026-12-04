"""DB 접근: SQLite 연결, 쓰기 트랜잭션, 스레드 실행.

규칙(docs/architecture.md "DB: SQLite", "프로세스 1개 원칙")
- 연결은 이 모듈의 `connect()` 한 곳에서만 연다. PRAGMA 설정이 여기 모여 있다.
- 연결은 자동 커밋 모드로 열고, 쓰기는 `write_transaction()`으로 `BEGIN IMMEDIATE`부터 시작한다.
- DB 함수는 동기 함수로 쓰고, 엔드포인트(async)에서는 `Database.run()`으로 스레드에서 부른다.
- 앱이 떠 있는 동안 연결 하나(`_keeper`)를 열어 둔다. 요청용 연결이 닫힐 때마다
  "마지막 연결"이 되어 WAL 체크포인트를 치르는 일을 막는다.

나중에 DB를 바꾸게 되면 이 모듈과 마이그레이션만 바꾸고, 다른 코드는 이 모듈의 함수만 부른다.
"""

import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import anyio.to_thread

logger = logging.getLogger(__name__)

# STRICT 테이블이 3.37.0부터 있다.
MIN_SQLITE_VERSION = (3, 37, 0)

BUSY_TIMEOUT_MS = 5000

# 연결마다 다시 켜야 하는 설정. journal_mode=WAL은 DB 파일에 남으므로 시작할 때 한 번만 건다.
_CONNECTION_PRAGMAS = (
    "PRAGMA foreign_keys = ON",
    f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}",
    "PRAGMA synchronous = NORMAL",
    "PRAGMA secure_delete = ON",
)


class DatabaseError(RuntimeError):
    """DB를 쓸 수 없는 상태(버전 부족, 설정 실패 등). 앱 시작을 멈춘다."""


def check_sqlite_version(version: tuple[int, int, int] | None = None) -> None:
    """SQLite가 STRICT 테이블을 지원하는 버전인지 확인한다."""
    actual = version or sqlite3.sqlite_version_info
    if actual < MIN_SQLITE_VERSION:
        need = ".".join(map(str, MIN_SQLITE_VERSION))
        have = ".".join(map(str, actual))
        raise DatabaseError(f"SQLite {need} 이상이 필요합니다(현재 {have}).")


def connect(path: Path | str) -> sqlite3.Connection:
    """연결을 열고 연결마다 필요한 PRAGMA를 설정한다.

    `autocommit=True`라 sqlite3 모듈이 트랜잭션을 몰래 열지 않는다.
    트랜잭션은 `write_transaction()`이 `BEGIN IMMEDIATE`와 `COMMIT`으로 직접 연다.
    """
    conn = sqlite3.connect(path, autocommit=True, timeout=BUSY_TIMEOUT_MS / 1000)
    try:
        for pragma in _CONNECTION_PRAGMAS:
            conn.execute(pragma)
        # foreign_keys는 트랜잭션 안에서 켜면 조용히 무시되므로 실제 값을 확인한다.
        if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise DatabaseError("foreign_keys를 켜지 못했습니다.")
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """쓰기 트랜잭션. `BEGIN IMMEDIATE`로 시작해 블록이 끝나면 커밋한다.

    읽다가 쓰기로 바뀌는 트랜잭션(`BEGIN DEFERRED`)은 busy_timeout이 있어도 바로
    SQLITE_BUSY로 실패할 수 있으므로, 쓰기는 처음부터 쓰기 잠금을 잡는다.
    예외가 나면 되돌린다. 트리거의 RAISE(ABORT)는 그 문장만 되돌리고 트랜잭션은
    열어 두므로, 여기서 ROLLBACK해야 앞서 실행한 문장까지 함께 취소된다.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


class Database:
    """앱 하나에 하나. 시작할 때 `open()`, 끝날 때 `close()`를 부른다."""

    def __init__(self, path: Path, migrations_dir: Path | None = None) -> None:
        self.path = path
        self.migrations_dir = migrations_dir
        self._keeper: sqlite3.Connection | None = None
        # open()이 적용을 마친 스키마 버전. 헬스 체크가 DB의 값과 비교한다.
        self.schema_version: int | None = None

    def open(self) -> None:
        """버전 확인, WAL 설정, 마이그레이션 적용을 하고 연결 하나를 열어 둔다."""
        # migrations 모듈이 이 모듈의 write_transaction을 쓰므로 여기서 가져온다.
        from app import migrations

        check_sqlite_version()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        keeper = connect(self.path)
        try:
            mode = keeper.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if mode != "wal":
                raise DatabaseError(f"WAL 모드를 켜지 못했습니다(현재 {mode}).")
            version = migrations.migrate(keeper, self.migrations_dir or migrations.MIGRATIONS_DIR)
        except BaseException:
            keeper.close()
            raise
        self._keeper = keeper
        self.schema_version = version
        logger.info("DB 준비 완료(스키마 버전 %d, SQLite %s)", version, sqlite3.sqlite_version)

    def close(self) -> None:
        if self._keeper is not None:
            self._keeper.close()
            self._keeper = None

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """요청 하나에 쓸 연결. 블록이 끝나면 닫는다. 연결을 연 스레드에서만 쓴다."""
        conn = connect(self.path)
        try:
            yield conn
        finally:
            conn.close()

    async def run[T](self, func: Callable[[sqlite3.Connection], T]) -> T:
        """동기 DB 함수를 스레드에서 실행한다. 엔드포인트는 DB를 이 메서드로만 부른다.

        연결을 여는 일부터 닫는 일까지 같은 스레드에서 하므로 연결을 스레드 사이에 넘기지 않는다.
        예: `count = await db.run(lambda conn: queries.count_questions(conn, class_id))`
        """

        def work() -> T:
            with self.connection() as conn:
                return func(conn)

        return await anyio.to_thread.run_sync(work)


def ping(conn: sqlite3.Connection) -> int:
    """DB에 닿는지 확인하고 적용된 스키마 버전(`user_version`)을 돌려준다(헬스 체크용)."""
    return conn.execute("PRAGMA user_version").fetchone()[0]
