import sqlite3
import threading
from pathlib import Path

import anyio
import pytest

from app import db as db_module
from app.clock import utc_now
from app.codes import (
    hash_token,
    new_class_public_id,
    new_entry_code,
    new_show_code,
    new_token,
)
from app.db import Database, DatabaseError, check_sqlite_version, write_transaction


def insert_class(conn: sqlite3.Connection, title: str = "예시 강의") -> int:
    now = utc_now()
    cursor = conn.execute(
        """
        INSERT INTO classes (public_id, entry_code, show_code, admin_token_hash, title,
                             created_at, entry_expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_class_public_id(),
            new_entry_code(),
            new_show_code(),
            hash_token(new_token()),
            title,
            now,
            now,
        ),
    )
    return cursor.lastrowid


def test_connect_sets_pragmas(conn: sqlite3.Connection) -> None:
    # 데이터 모델 문서가 요구한 확인: 연결 함수가 연 연결에서 foreign_keys가 켜져 있다.
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
    assert conn.execute("PRAGMA secure_delete").fetchone()[0] == 1
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert conn.autocommit is True
    assert not conn.in_transaction


def test_foreign_keys_cascade_on_class_delete(conn: sqlite3.Connection) -> None:
    with write_transaction(conn):
        class_id = insert_class(conn)
        conn.execute(
            "INSERT INTO participants (class_id, token_hash, created_at) VALUES (?, ?, ?)",
            (class_id, hash_token(new_token()), utc_now()),
        )
    with write_transaction(conn):
        conn.execute("DELETE FROM classes WHERE id = ?", (class_id,))
    assert conn.execute("SELECT COUNT(*) FROM participants").fetchone()[0] == 0


def test_write_transaction_commits(conn: sqlite3.Connection) -> None:
    with write_transaction(conn):
        assert conn.in_transaction
        insert_class(conn)
    assert not conn.in_transaction
    assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 1


def test_write_transaction_rolls_back_earlier_statements(conn: sqlite3.Connection) -> None:
    # 두 번째 문장이 CHECK에 걸리면 첫 번째 문장까지 함께 취소된다.
    with pytest.raises(sqlite3.IntegrityError), write_transaction(conn):
        insert_class(conn)
        insert_class(conn, title="")
    assert not conn.in_transaction
    assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 0


def test_write_transaction_rolls_back_after_trigger_abort(conn: sqlite3.Connection) -> None:
    # 트리거의 RAISE(ABORT)는 그 문장만 되돌리고 트랜잭션을 열어 둔다. 도우미가 마저 되돌린다.
    with write_transaction(conn):
        class_id = insert_class(conn)
        participant_id = conn.execute(
            "INSERT INTO participants (class_id, token_hash, created_at) VALUES (?, ?, ?)",
            (class_id, hash_token(new_token()), utc_now()),
        ).lastrowid
        question_id = conn.execute(
            "INSERT INTO questions (class_id, participant_id, body, created_at)"
            " VALUES (?, ?, '질문 원문', ?)",
            (class_id, participant_id, utc_now()),
        ).lastrowid
    frozen = pytest.raises(sqlite3.IntegrityError, match="questions_content_is_frozen")
    with frozen, write_transaction(conn):
        insert_class(conn, title="되돌려질 클래스")
        conn.execute("UPDATE questions SET body = '요약문' WHERE id = ?", (question_id,))
    assert not conn.in_transaction
    assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 1
    assert conn.execute("SELECT body FROM questions").fetchone()[0] == "질문 원문"


def test_check_sqlite_version() -> None:
    check_sqlite_version((3, 37, 0))
    check_sqlite_version()  # 실제 실행 환경
    with pytest.raises(DatabaseError):
        check_sqlite_version((3, 36, 9))


def test_open_refuses_old_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db_module.sqlite3, "sqlite_version_info", (3, 31, 1))
    database = Database(tmp_path / "old.db")
    with pytest.raises(DatabaseError):
        database.open()


def test_open_keeps_one_connection_until_close(db: Database) -> None:
    assert db._keeper is not None
    assert db.schema_version is not None and db.schema_version >= 1
    db.close()
    assert db._keeper is None
    db.close()  # 두 번 닫아도 괜찮다


def test_run_executes_in_worker_thread(db: Database) -> None:
    main_thread = threading.get_ident()

    def work(conn: sqlite3.Connection) -> tuple[int, int]:
        return threading.get_ident(), conn.execute("PRAGMA foreign_keys").fetchone()[0]

    thread_id, foreign_keys = anyio.run(db.run, work)
    assert thread_id != main_thread
    assert foreign_keys == 1
