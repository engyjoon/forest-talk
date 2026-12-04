-- 0001_init: 첫 스키마(테이블 14개, 뷰 3개, 트리거 7개)
--
-- docs/data-model.md "테이블 정의"의 sql 블록을 적힌 순서 그대로 이어 붙인 파일이다.
-- 고칠 때는 문서를 먼저 고치고 이 파일을 같이 맞춘다(tests/test_schema_doc.py가 비교한다).
-- 마이그레이션 실행기가 파일 하나를 트랜잭션 하나로 적용하므로 BEGIN·COMMIT을 쓰지 않는다.

CREATE TABLE classes (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    public_id             TEXT    NOT NULL UNIQUE
                          CHECK (length(public_id) = 16 AND public_id NOT GLOB '*[^0-9a-hjkmnp-tv-z]*'),
    entry_code            TEXT    NOT NULL UNIQUE
                          CHECK (length(entry_code) = 10 AND entry_code NOT GLOB '*[^0-9a-hjkmnp-tv-z]*'),
    show_code             TEXT    NOT NULL UNIQUE
                          CHECK (length(show_code) = 12 AND show_code NOT GLOB '*[^0-9a-hjkmnp-tv-z]*'),
    admin_token_hash      TEXT    NOT NULL CHECK (length(admin_token_hash) = 64),
    title                 TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 100),
    starts_at             TEXT    CHECK (starts_at GLOB '????-??-??T??:??:??.???Z'),
    expected_participants INTEGER CHECK (expected_participants > 0),
    allow_nickname        INTEGER NOT NULL DEFAULT 1 CHECK (allow_nickname IN (0, 1)),
    top_n                 INTEGER NOT NULL DEFAULT 3 CHECK (top_n BETWEEN 1 AND 20),
    version               INTEGER NOT NULL DEFAULT 0,
    materials_changed_at  TEXT    CHECK (materials_changed_at GLOB '????-??-??T??:??:??.???Z'),
    created_at            TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    entry_expires_at      TEXT    NOT NULL CHECK (entry_expires_at GLOB '????-??-??T??:??:??.???Z'),
    closed_at             TEXT    CHECK (closed_at GLOB '????-??-??T??:??:??.???Z'),
    delete_after          TEXT    CHECK (delete_after GLOB '????-??-??T??:??:??.???Z'),
    CHECK ((closed_at IS NULL) = (delete_after IS NULL)),
    CHECK (closed_at IS NULL OR entry_expires_at <= closed_at)
) STRICT;

CREATE INDEX classes_by_delete_after ON classes (delete_after) WHERE delete_after IS NOT NULL;

CREATE TABLE admin_sessions (
    id          INTEGER PRIMARY KEY,
    class_id    INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    token_hash  TEXT    NOT NULL UNIQUE CHECK (length(token_hash) = 64),
    created_via TEXT    NOT NULL CHECK (created_via IN ('token', 'handoff')),
    created_at  TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    expires_at  TEXT    NOT NULL CHECK (expires_at GLOB '????-??-??T??:??:??.???Z')
) STRICT;

CREATE INDEX admin_sessions_by_class ON admin_sessions (class_id);

CREATE TABLE admin_handoff_codes (
    class_id   INTEGER PRIMARY KEY REFERENCES classes (id) ON DELETE CASCADE,
    code_hash  TEXT    NOT NULL UNIQUE CHECK (length(code_hash) = 64),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    expires_at TEXT    NOT NULL CHECK (expires_at GLOB '????-??-??T??:??:??.???Z')
) STRICT;

CREATE TABLE participants (
    id         INTEGER PRIMARY KEY,
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    token_hash TEXT    NOT NULL UNIQUE CHECK (length(token_hash) = 64),
    nickname   TEXT    CHECK (length(nickname) BETWEEN 1 AND 20),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id)
) STRICT;

CREATE TABLE questions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id       INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    participant_id INTEGER NOT NULL,
    cluster_id     INTEGER,
    body           TEXT    NOT NULL CHECK (length(body) BETWEEN 1 AND 1000),
    author_name    TEXT    CHECK (length(author_name) BETWEEN 1 AND 20),
    created_at     TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id),
    FOREIGN KEY (class_id, participant_id) REFERENCES participants (class_id, id) ON DELETE CASCADE,
    FOREIGN KEY (class_id, cluster_id) REFERENCES clusters (class_id, id)
) STRICT;

CREATE INDEX questions_by_participant ON questions (participant_id, created_at);
CREATE INDEX questions_by_cluster ON questions (class_id, cluster_id);

CREATE TRIGGER questions_content_is_frozen
BEFORE UPDATE OF id, class_id, participant_id, body, author_name, created_at ON questions
BEGIN
    SELECT RAISE(ABORT, 'questions_content_is_frozen');
END;

CREATE TABLE likes (
    class_id       INTEGER NOT NULL,
    question_id    INTEGER NOT NULL,
    participant_id INTEGER NOT NULL,
    created_at     TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    PRIMARY KEY (question_id, participant_id),
    FOREIGN KEY (class_id, question_id) REFERENCES questions (class_id, id) ON DELETE CASCADE,
    FOREIGN KEY (class_id, participant_id) REFERENCES participants (class_id, id) ON DELETE CASCADE
) STRICT, WITHOUT ROWID;

CREATE INDEX likes_by_participant ON likes (class_id, participant_id);

CREATE VIEW question_feed AS
SELECT q.id,
       q.class_id,
       q.body,
       q.author_name,
       q.created_at,
       (SELECT COUNT(*) FROM likes AS l WHERE l.question_id = q.id) AS like_count
FROM questions AS q;

CREATE TABLE materials (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id     INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    title        TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    format       TEXT    NOT NULL CHECK (format IN ('md', 'txt')),
    source_type  TEXT    NOT NULL CHECK (source_type IN ('upload', 'url')),
    source_url   TEXT    CHECK (source_url LIKE 'https://%'),
    content      TEXT    NOT NULL CHECK (length(content) > 0),
    content_hash TEXT    NOT NULL CHECK (length(content_hash) = 64),
    byte_size    INTEGER NOT NULL CHECK (byte_size > 0),
    created_at   TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    fetched_at   TEXT    NOT NULL CHECK (fetched_at GLOB '????-??-??T??:??:??.???Z'),
    updated_at   TEXT    NOT NULL CHECK (updated_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id),
    CHECK ((source_type = 'url') = (source_url IS NOT NULL))
) STRICT;

CREATE UNIQUE INDEX materials_by_source_url ON materials (class_id, source_url) WHERE source_url IS NOT NULL;

CREATE TABLE sections (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id     INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    material_id  INTEGER NOT NULL,
    position     INTEGER NOT NULL CHECK (position >= 1),
    level        INTEGER NOT NULL CHECK (level BETWEEN 0 AND 6),
    title        TEXT    NOT NULL,
    heading_path TEXT    NOT NULL,
    body         TEXT    NOT NULL,
    UNIQUE (class_id, material_id, position),
    FOREIGN KEY (class_id, material_id) REFERENCES materials (class_id, id) ON DELETE CASCADE
) STRICT;

CREATE TABLE clusters (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    title      TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    updated_at TEXT    NOT NULL CHECK (updated_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id)
) STRICT;

CREATE TABLE answers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id      INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    cluster_id    INTEGER NOT NULL UNIQUE,
    status        TEXT    NOT NULL CHECK (status IN ('draft', 'handed_off', 'approved')),
    question_text TEXT    NOT NULL CHECK (length(question_text) BETWEEN 1 AND 300),
    body          TEXT    NOT NULL DEFAULT '' CHECK (length(body) <= 4000),
    revision      INTEGER NOT NULL DEFAULT 1,
    generated_at  TEXT    CHECK (generated_at GLOB '????-??-??T??:??:??.???Z'),
    edited_at     TEXT    CHECK (edited_at GLOB '????-??-??T??:??:??.???Z'),
    approved_at   TEXT    CHECK (approved_at GLOB '????-??-??T??:??:??.???Z'),
    created_at    TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    updated_at    TEXT    NOT NULL CHECK (updated_at GLOB '????-??-??T??:??:??.???Z'),
    CHECK ((status = 'handed_off') = (body = '')),
    CHECK ((status = 'approved') = (approved_at IS NOT NULL)),
    CHECK (generated_at IS NOT NULL OR edited_at IS NOT NULL),
    FOREIGN KEY (class_id, cluster_id) REFERENCES clusters (class_id, id)
) STRICT;

CREATE INDEX answers_by_class_status ON answers (class_id, status, approved_at);

CREATE TABLE answer_sections (
    answer_id      INTEGER NOT NULL REFERENCES answers (id) ON DELETE CASCADE,
    position       INTEGER NOT NULL CHECK (position >= 1),
    section_id     INTEGER REFERENCES sections (id) ON DELETE SET NULL,
    material_title TEXT    NOT NULL,
    heading_path   TEXT    NOT NULL,
    PRIMARY KEY (answer_id, position)
) STRICT, WITHOUT ROWID;

CREATE INDEX answer_sections_by_section ON answer_sections (section_id);

CREATE TRIGGER answers_no_insert_approved
BEFORE INSERT ON answers
WHEN NEW.status = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'answers_no_insert_approved');
END;

CREATE TRIGGER answers_approve_only_from_draft
BEFORE UPDATE OF status ON answers
WHEN NEW.status = 'approved' AND OLD.status <> 'draft'
BEGIN
    SELECT RAISE(ABORT, 'answers_approve_only_from_draft');
END;

CREATE TRIGGER answers_approved_is_frozen
BEFORE UPDATE ON answers
WHEN OLD.status = 'approved' AND NEW.status = 'approved'
BEGIN
    SELECT RAISE(ABORT, 'answers_approved_is_frozen');
END;

CREATE TRIGGER answer_sections_guard_insert
AFTER INSERT ON answer_sections
BEGIN
    SELECT RAISE(ABORT, 'answer_sections_approved_is_frozen')
    WHERE EXISTS (SELECT 1 FROM answers WHERE id = NEW.answer_id AND status = 'approved');
    UPDATE answers SET revision = revision + 1 WHERE id = NEW.answer_id;
END;

CREATE TRIGGER answer_sections_guard_update
AFTER UPDATE OF answer_id, position, material_title, heading_path ON answer_sections
BEGIN
    SELECT RAISE(ABORT, 'answer_sections_approved_is_frozen')
    WHERE EXISTS (SELECT 1 FROM answers WHERE id IN (OLD.answer_id, NEW.answer_id) AND status = 'approved');
    UPDATE answers SET revision = revision + 1 WHERE id IN (OLD.answer_id, NEW.answer_id);
END;

CREATE TRIGGER answer_sections_guard_delete
AFTER DELETE ON answer_sections
BEGIN
    SELECT RAISE(ABORT, 'answer_sections_approved_is_frozen')
    WHERE EXISTS (SELECT 1 FROM answers WHERE id = OLD.answer_id AND status = 'approved');
    UPDATE answers SET revision = revision + 1 WHERE id = OLD.answer_id;
END;

CREATE VIEW published_answers AS
SELECT id, class_id, question_text, body, approved_at
FROM answers
WHERE status = 'approved';

CREATE VIEW published_answer_sections AS
SELECT a.class_id, s.answer_id, s.position, s.material_title, s.heading_path
FROM answer_sections AS s
JOIN answers AS a ON a.id = s.answer_id
WHERE a.status = 'approved';

CREATE TABLE ai_calls (
    id                 INTEGER PRIMARY KEY,
    class_id           INTEGER REFERENCES classes (id) ON DELETE SET NULL,
    purpose            TEXT    NOT NULL,
    model              TEXT    NOT NULL,
    outcome            TEXT    NOT NULL CHECK (outcome IN ('ok', 'refusal', 'error')),
    error_code         TEXT,
    input_tokens       INTEGER NOT NULL DEFAULT 0,
    output_tokens      INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens  INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    cost_micros        INTEGER NOT NULL DEFAULT 0,
    duration_ms        INTEGER NOT NULL DEFAULT 0,
    created_at         TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z')
) STRICT;

CREATE INDEX ai_calls_by_time ON ai_calls (created_at);
CREATE INDEX ai_calls_by_class ON ai_calls (class_id);

CREATE TABLE ai_status (
    class_id             INTEGER PRIMARY KEY REFERENCES classes (id) ON DELETE CASCADE,
    last_started_at      TEXT    CHECK (last_started_at GLOB '????-??-??T??:??:??.???Z'),
    last_success_at      TEXT    CHECK (last_success_at GLOB '????-??-??T??:??:??.???Z'),
    last_failure_at      TEXT    CHECK (last_failure_at GLOB '????-??-??T??:??:??.???Z'),
    last_error_code      TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0
) STRICT;

CREATE TABLE jobs (
    name                 TEXT    PRIMARY KEY,
    last_started_at      TEXT    CHECK (last_started_at GLOB '????-??-??T??:??:??.???Z'),
    last_success_at      TEXT    CHECK (last_success_at GLOB '????-??-??T??:??:??.???Z'),
    last_failure_at      TEXT    CHECK (last_failure_at GLOB '????-??-??T??:??:??.???Z'),
    last_error_code      TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0
) STRICT, WITHOUT ROWID;
