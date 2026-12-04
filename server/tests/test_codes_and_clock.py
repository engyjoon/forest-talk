import re
import sqlite3
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.clock import UTC_TEXT_GLOB, format_utc, utc_now
from app.codes import (
    CODE_ALPHABET,
    hash_token,
    new_class_public_id,
    new_entry_code,
    new_show_code,
    new_token,
    normalize_code,
)
from app.db import write_transaction

UTC_TEXT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

# 테이블 CHECK와 같은 글자 집합 조건
CODE_GLOB_REJECT = "*[^0-9a-hjkmnp-tv-z]*"


def test_code_alphabet_matches_check_constraint(migrated_conn: sqlite3.Connection) -> None:
    assert len(CODE_ALPHABET) == len(set(CODE_ALPHABET)) == 32
    for letter in "ilou":
        assert letter not in CODE_ALPHABET
    for letter in CODE_ALPHABET:
        rejected = migrated_conn.execute("SELECT ? GLOB ?", (letter, CODE_GLOB_REJECT)).fetchone()
        assert rejected[0] == 0, letter
    # 소문자 a~z 중 집합 밖 글자는 CHECK가 거부한다
    for letter in "abcdefghijklmnopqrstuvwxyz":
        rejected = migrated_conn.execute("SELECT ? GLOB ?", (letter, CODE_GLOB_REJECT)).fetchone()
        assert bool(rejected[0]) == (letter not in CODE_ALPHABET), letter


@pytest.mark.parametrize(
    ("make", "length"),
    [(new_class_public_id, 16), (new_entry_code, 10), (new_show_code, 12)],
)
def test_code_shape(make, length: int) -> None:
    codes = {make() for _ in range(200)}
    assert len(codes) == 200  # 겹치지 않음(무작위)
    for code in codes:
        assert len(code) == length
        assert set(code) <= set(CODE_ALPHABET)


def test_normalize_code() -> None:
    assert normalize_code(" 7K3M9X2PQD ") == "7k3m9x2pqd"


def test_token_and_hash() -> None:
    token = new_token()
    assert len(token) == 43
    assert new_token() != token
    digest = hash_token(token)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    # SHA-256 시험 벡터
    abc_digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert hash_token("abc") == abc_digest


def test_utc_now_format() -> None:
    now = utc_now()
    assert UTC_TEXT.fullmatch(now)
    assert len(now) == 24


def test_format_utc() -> None:
    kst = timezone(timedelta(hours=9))
    moment = datetime(2026, 12, 4, 10, 23, 45, 678901, tzinfo=kst)
    assert format_utc(moment) == "2026-12-04T01:23:45.678Z"
    assert format_utc(datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)) == "2026-01-02T03:04:05.000Z"
    with pytest.raises(ValueError):
        format_utc(datetime(2026, 12, 4, 1, 23, 45))


def test_utc_now_matches_sqlite_format(migrated_conn: sqlite3.Connection) -> None:
    now = utc_now()
    glob, same_length = migrated_conn.execute(
        "SELECT ? GLOB ?, length(strftime('%Y-%m-%dT%H:%M:%fZ', 'now')) = length(?)",
        (now, UTC_TEXT_GLOB, now),
    ).fetchone()
    assert glob == 1
    assert same_length == 1


def test_generated_values_pass_table_checks(migrated_conn: sqlite3.Connection) -> None:
    conn = migrated_conn
    now = utc_now()
    with write_transaction(conn):
        class_id = conn.execute(
            """
            INSERT INTO classes (public_id, entry_code, show_code, admin_token_hash, title,
                                 starts_at, created_at, entry_expires_at)
            VALUES (?, ?, ?, ?, '예시 강의', ?, ?, ?)
            """,
            (
                new_class_public_id(),
                new_entry_code(),
                new_show_code(),
                hash_token(new_token()),
                now,
                now,
                now,
            ),
        ).lastrowid
        conn.execute(
            "INSERT INTO admin_sessions (class_id, token_hash, created_via, created_at, expires_at)"
            " VALUES (?, ?, 'token', ?, ?)",
            (class_id, hash_token(new_token()), now, now),
        )
        conn.execute(
            "INSERT INTO admin_handoff_codes (class_id, code_hash, created_at, expires_at)"
            " VALUES (?, ?, ?, ?)",
            (class_id, hash_token(new_token()), now, now),
        )
        conn.execute(
            "INSERT INTO participants (class_id, token_hash, created_at) VALUES (?, ?, ?)",
            (class_id, hash_token(new_token()), now),
        )
    assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == 1


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("public_id", "p9d2k7m4x8q3w6t"),  # 15자
        ("entry_code", "7k3m9x2pqi"),  # 집합 밖 글자 i
        ("show_code", "H4N8W2C6T0ZR"),  # 대문자
        ("created_at", "2026-12-04T01:23:45Z"),  # 밀리초 없음
        ("created_at", "2026-12-04T01:23:45.678+00:00"),  # Z가 아님
    ],
)
def test_checks_reject_wrong_shapes(
    migrated_conn: sqlite3.Connection, column: str, bad_value: str
) -> None:
    now = utc_now()
    values = {
        "public_id": new_class_public_id(),
        "entry_code": new_entry_code(),
        "show_code": new_show_code(),
        "admin_token_hash": hash_token(new_token()),
        "title": "예시 강의",
        "created_at": now,
        "entry_expires_at": now,
    }
    values[column] = bad_value
    columns = ", ".join(values)
    placeholders = ", ".join("?" for _ in values)
    with pytest.raises(sqlite3.IntegrityError):
        migrated_conn.execute(
            f"INSERT INTO classes ({columns}) VALUES ({placeholders})", tuple(values.values())
        )
