import shutil
import sqlite3
from pathlib import Path

import pytest

from app import migrations
from app.db import connect

EXPECTED_TABLES = {
    "classes",
    "admin_sessions",
    "admin_handoff_codes",
    "participants",
    "questions",
    "likes",
    "materials",
    "sections",
    "clusters",
    "answers",
    "answer_sections",
    "ai_calls",
    "ai_status",
    "jobs",
}
EXPECTED_VIEWS = {"question_feed", "published_answers", "published_answer_sections"}
EXPECTED_TRIGGERS = {
    "questions_content_is_frozen",
    "answers_no_insert_approved",
    "answers_approve_only_from_draft",
    "answers_approved_is_frozen",
    "answer_sections_guard_insert",
    "answer_sections_guard_update",
    "answer_sections_guard_delete",
}
EXPECTED_INDEXES = {
    "classes_by_delete_after",
    "admin_sessions_by_class",
    "questions_by_participant",
    "questions_by_cluster",
    "likes_by_participant",
    "materials_by_source_url",
    "answers_by_class_status",
    "answer_sections_by_section",
    "ai_calls_by_time",
    "ai_calls_by_class",
}


def schema_objects(conn: sqlite3.Connection) -> dict[str, set[str]]:
    """사용자가 만든 스키마 객체. SQLite 내부 객체(sqlite_sequence, 자동 인덱스)는 뺀다."""
    rows = conn.execute(
        "SELECT type, name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    ).fetchall()
    result: dict[str, set[str]] = {"table": set(), "view": set(), "trigger": set(), "index": set()}
    for kind, name in rows:
        result[kind].add(name)
    return result


def schema_snapshot(conn: sqlite3.Connection) -> list[tuple[str, str, str | None]]:
    return conn.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY rowid").fetchall()


def test_migrate_empty_db_creates_full_schema(tmp_path: Path) -> None:
    conn = connect(tmp_path / "empty.db")
    try:
        assert migrations.current_version(conn) == 0
        version = migrations.migrate(conn)
        objects = schema_objects(conn)
        assert objects["table"] == EXPECTED_TABLES
        assert objects["view"] == EXPECTED_VIEWS
        assert objects["trigger"] == EXPECTED_TRIGGERS
        assert objects["index"] == EXPECTED_INDEXES
        assert len(EXPECTED_TABLES) == 14
        assert len(EXPECTED_VIEWS) == 3
        assert len(EXPECTED_TRIGGERS) == 7
        assert version == len(migrations.find_migrations()) >= 1
        assert migrations.current_version(conn) == version
        assert not conn.in_transaction
    finally:
        conn.close()


def test_migrate_twice_is_idempotent(tmp_path: Path) -> None:
    conn = connect(tmp_path / "twice.db")
    try:
        first_version = migrations.migrate(conn)
        first = schema_snapshot(conn)
        second_version = migrations.migrate(conn)
        assert second_version == first_version
        assert schema_snapshot(conn) == first
    finally:
        conn.close()


def test_failed_migration_rolls_back_whole_file(tmp_path: Path) -> None:
    directory = tmp_path / "migrations"
    directory.mkdir()
    shutil.copy(migrations.MIGRATIONS_DIR / "0001_init.sql", directory / "0001_init.sql")
    # 앞 문장은 성공하고 뒤 문장이 실패하는 파일. 앞 문장의 변경까지 되돌아가야 한다.
    (directory / "0002_broken.sql").write_text(
        "CREATE TABLE half_done (id INTEGER PRIMARY KEY) STRICT;\n"
        "INSERT INTO no_such_table VALUES (1);\n",
        encoding="utf-8",
    )
    conn = connect(tmp_path / "broken.db")
    try:
        with pytest.raises(sqlite3.OperationalError):
            migrations.migrate(conn, directory)
        assert migrations.current_version(conn) == 1
        assert not conn.in_transaction
        names = {row[0] for row in conn.execute("SELECT name FROM sqlite_schema")}
        assert "half_done" not in names
        assert "classes" in names
    finally:
        conn.close()


def test_migration_numbers_must_be_contiguous(tmp_path: Path) -> None:
    (tmp_path / "0001_a.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "0003_c.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(migrations.MigrationError):
        migrations.find_migrations(tmp_path)


def test_migration_file_name_is_checked(tmp_path: Path) -> None:
    (tmp_path / "1_init.sql").write_text("SELECT 1;", encoding="utf-8")
    with pytest.raises(migrations.MigrationError):
        migrations.find_migrations(tmp_path)


def test_refuses_db_newer_than_code(tmp_path: Path) -> None:
    conn = connect(tmp_path / "newer.db")
    try:
        conn.execute("PRAGMA user_version = 99")
        with pytest.raises(migrations.MigrationError):
            migrations.migrate(conn)
    finally:
        conn.close()
