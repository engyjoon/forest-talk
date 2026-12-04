"""`0001_init.sql`이 `docs/data-model.md`의 DDL과 같은지 확인한다.

문서의 "테이블 정의" 절에 있는 sql 블록에서 문장을 뽑고, 마이그레이션 파일의 문장과
순서까지 비교한다. 주석과 공백 차이는 무시하고 그 밖의 글자는 모두 같아야 한다.
스키마를 바꿀 때는 문서를 먼저 고치고(문서의 "넣지 않은 것과 나중에 넣는 방법"),
새 번호의 마이그레이션을 더한다. 그때 이 테스트는 "문서 = 0001 + 이후 파일들"을 비교하도록 고친다.
"""

import re
import sqlite3
from pathlib import Path

from app import migrations

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_MODEL_DOC = REPO_ROOT / "docs" / "data-model.md"
INIT_MIGRATION = migrations.MIGRATIONS_DIR / "0001_init.sql"


def doc_ddl() -> str:
    text = DATA_MODEL_DOC.read_text(encoding="utf-8")
    start = text.index("\n## 테이블 정의\n")
    end = text.index("\n## ", start + 1)
    blocks = re.findall(r"^```sql\n(.*?)^```", text[start:end], flags=re.DOTALL | re.MULTILINE)
    assert blocks, "문서에서 sql 블록을 찾지 못했습니다."
    return "\n".join(blocks)


def split_statements(script: str) -> list[str]:
    """SQL 스크립트를 문장 단위로 나눈다. 트리거 본문 안의 `;`는 SQLite 판정에 맡긴다."""
    statements: list[str] = []
    buffer: list[str] = []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        buffer.append(line)
        candidate = "\n".join(buffer)
        if sqlite3.complete_statement(candidate):
            statements.append(" ".join(candidate.split()))
            buffer = []
    assert not "".join(buffer).strip(), f"끝나지 않은 문장이 있습니다: {buffer}"
    return statements


def test_init_migration_matches_data_model_doc() -> None:
    expected = split_statements(doc_ddl())
    actual = split_statements(INIT_MIGRATION.read_text(encoding="utf-8"))
    assert len(expected) == 34  # 테이블 14, 인덱스 10, 뷰 3, 트리거 7
    assert actual == expected


def test_init_migration_has_no_transaction_control() -> None:
    # 트랜잭션은 실행기가 연다. 파일에 BEGIN·COMMIT이 있으면 "파일 하나 = 트랜잭션 하나"가 깨진다.
    for statement in split_statements(INIT_MIGRATION.read_text(encoding="utf-8")):
        first_word = statement.split()[0].upper()
        assert first_word == "CREATE", statement


def test_data_model_doc_exists() -> None:
    assert DATA_MODEL_DOC.is_file()
