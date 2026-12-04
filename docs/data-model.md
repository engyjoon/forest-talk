# 포레스트 톡 데이터 모델

작성일: 2026-12-04 · 로드맵 작업: M0-2 · 기준 문서: [기획서](planning.md), [개발 로드맵](roadmap.md), [아키텍처](architecture.md)

M0-2에서 정한 테이블 구조와 그 근거를 적습니다. M0-3은 이 문서의 `CREATE` 문을 첫 마이그레이션(`server/migrations/0001_init.sql`)으로 옮기고, M1~M3은 "화면별 조회 범위"와 "주요 쓰기 흐름"의 SQL을 바탕으로 코드를 작성합니다. 이 문서의 DDL과 쓰기 흐름은 SQLite 3.51에서 실행해 제약, 연쇄 삭제, 조건부 UPDATE가 적힌 대로 동작하는 것을 확인했습니다.

## 결정 요약

| 영역 | 결정 |
| --- | --- |
| 구성 | 테이블 14개, 뷰 3개, 트리거 7개. 모두 `STRICT` 테이블 |
| 기본 키 | 내부용 정수 ID. 주소에 쓰는 값(클래스 ID, 입장 코드, 발표 코드)은 별도의 무작위 문자열 컬럼 |
| 클래스 경계 | 클래스에 속한 테이블은 모두 `class_id`를 직접 갖고, 같은 클래스 안의 부모는 `(class_id, id)` 복합 외래 키로 가리킴 |
| 시각 | UTC, `2026-12-04T01:23:45.678Z` 형식의 TEXT 한 가지. 컬럼마다 CHECK로 형식 강제 |
| 비밀값 | 관리자 토큰, 관리 세션, 강사용 QR 코드, 참여자 쿠키 값은 모두 SHA-256 해시만 저장 |
| 승인 단위 | `answers` 한 행 = 대표 질문 문구 + 답변 본문. 상태 컬럼은 이 테이블에만 있음(`draft`, `handed_off`, `approved`) |
| 공개 경계 | 발표·참여자 화면은 뷰(`published_answers`, `published_answer_sections`, `question_feed`)만 읽음. AI 작업 영역인 `clusters`는 관리 화면만 읽음 |
| 공개 중 고정 | 승인된 답변의 행 전체와 근거 섹션, 질문 원문은 트리거로 고정. 뷰가 내보내는 값은 승인 없이 바뀌지 않음 |
| 중복 방지 | 공감은 기본 키 `(question_id, participant_id)`, 승인은 `status`와 `revision` 조건을 단 UPDATE의 변경 행 수 |
| 실시간 갱신 | `classes.version`을 화면에 보이는 변경과 같은 트랜잭션에서 1씩 올림 |
| 삭제 | `classes` 한 행을 지우면 그 클래스의 모든 데이터가 `ON DELETE CASCADE`로 함께 삭제. AI 호출 기록만 내용 없이 남음 |
| 식별 정보 | IP, User-Agent 컬럼 없음. 참여자는 클래스별 무작위 쿠키 값으로만 구분 |

## ERD

클래스에 속한 테이블은 모두 `classes`를 직접 가리키지만, 그림에서는 읽기 쉽도록 주요 관계만 그렸습니다.

```mermaid
erDiagram
    classes ||--o{ participants : "입장"
    classes ||--o{ materials : "자료 등록"
    classes ||--o{ clusters : "AI 묶기"
    classes ||--o{ admin_sessions : "관리 화면 로그인"
    classes ||--o| admin_handoff_codes : "강사용 QR"
    classes ||--o| ai_status : "AI 처리 상태"
    classes |o--o{ ai_calls : "AI 호출 기록"
    participants ||--o{ questions : "작성"
    participants ||--o{ likes : "누름"
    questions ||--o{ likes : "받음"
    clusters |o--o{ questions : "묶음"
    clusters ||--o| answers : "초안과 승인"
    answers ||--o{ answer_sections : "근거"
    sections |o--o{ answer_sections : "가리킴"
    materials ||--o{ sections : "제목 기준 분할"

    classes {
        INTEGER id PK
        TEXT public_id UK "관리 주소의 클래스 ID"
        TEXT entry_code UK "참여자 입장 코드"
        TEXT show_code UK "발표 화면 코드"
        TEXT admin_token_hash "관리자 토큰 해시"
        INTEGER version "SSE 버전 번호"
        TEXT entry_expires_at "입장 링크 만료"
        TEXT closed_at "종료"
        TEXT delete_after "자동 삭제 예정"
    }
    participants {
        INTEGER id PK
        INTEGER class_id FK
        TEXT token_hash UK "쿠키 값 해시"
        TEXT nickname "없으면 익명"
    }
    questions {
        INTEGER id PK
        INTEGER class_id FK
        INTEGER participant_id FK
        INTEGER cluster_id FK "없으면 아직 안 묶임"
        TEXT body
        TEXT author_name "없으면 익명 표시"
    }
    likes {
        INTEGER question_id PK
        INTEGER participant_id PK
        INTEGER class_id FK
    }
    clusters {
        INTEGER id PK
        INTEGER class_id FK
        TEXT title "AI 대표 질문"
    }
    answers {
        INTEGER id PK
        INTEGER class_id FK
        INTEGER cluster_id UK
        TEXT status "draft, handed_off, approved"
        TEXT question_text "승인 대상 질문 문구"
        TEXT body "승인 대상 답변"
        INTEGER revision "동시 수정·승인 방지"
    }
    answer_sections {
        INTEGER answer_id PK
        INTEGER position PK
        INTEGER section_id FK "자료가 바뀌면 NULL"
        TEXT heading_path "근거 섹션 이름 사본"
    }
    materials {
        INTEGER id PK
        INTEGER class_id FK
        TEXT source_type "upload, url"
        TEXT source_url
        TEXT content "원문"
        TEXT content_hash
    }
    sections {
        INTEGER id PK
        INTEGER material_id FK
        INTEGER position
        TEXT heading_path
        TEXT body
    }
    admin_sessions {
        INTEGER id PK
        INTEGER class_id FK
        TEXT token_hash UK
        TEXT expires_at
    }
    admin_handoff_codes {
        INTEGER class_id PK
        TEXT code_hash UK
        TEXT expires_at
    }
    ai_status {
        INTEGER class_id PK
        TEXT last_success_at
        TEXT last_failure_at
    }
    ai_calls {
        INTEGER id PK
        INTEGER class_id FK "클래스 삭제 뒤 NULL"
        INTEGER input_tokens
        INTEGER output_tokens
        INTEGER cost_micros
    }
    jobs {
        TEXT name PK
        TEXT last_success_at
        TEXT last_failure_at
    }
```

## 공통 규칙

### SQLite에서 고른 것

- **STRICT 테이블**: 모든 테이블에 `STRICT`를 붙입니다. 기본 SQLite는 INTEGER 컬럼에 문자열을 넣어도 받아 주므로, ORM 없이 SQL을 직접 쓰는 이 프로젝트에서는 타입 실수를 DB가 막아 주는 쪽이 안전합니다. SQLite 3.37 이상이 필요합니다.
- **외래 키**: 모든 관계에 외래 키를 걸고, 연결마다 `PRAGMA foreign_keys = ON`을 켭니다(아키텍처 문서의 연결 설정). 꺼져 있으면 연쇄 삭제가 조용히 동작하지 않으므로, M0-3의 테스트에 이 설정을 확인하는 항목을 둡니다.
- **불리언**: `INTEGER`에 `CHECK (컬럼 IN (0, 1))`을 겁니다.
- **글자 수 상한**: 본문 컬럼에는 넉넉한 길이 CHECK를 최후 방어선으로 둡니다. 실제 한도는 그보다 작은 값을 설정으로 두고 API에서 검사합니다(M1-3).
- **CHECK로 묶는 조건**: 함께 움직여야 하는 컬럼(예: `status = 'approved'`와 `approved_at`)은 테이블 CHECK로 묶어, 한쪽만 바꾸는 코드가 오류로 드러나게 합니다.

### 시각

아키텍처 문서가 정한 "UTC, ISO 8601"을 한 가지 표기로 좁힙니다.

- **형식**: `YYYY-MM-DDTHH:MM:SS.sssZ`(24자, 밀리초 3자리, 끝은 `Z`). 예: `2026-12-04T01:23:45.678Z`
- **이유**: 길이와 자리가 고정이면 문자열 비교가 곧 시간 비교입니다. 만료·보관 기간·속도 제한은 모두 `컬럼 > :now` 같은 문자열 비교로 처리합니다. `+00:00`과 `Z`, 밀리초가 있는 값과 없는 값이 섞이면 비교가 조용히 틀리므로, 시각 컬럼마다 `CHECK (컬럼 GLOB '????-??-??T??:??:??.???Z')`를 겁니다.
- **만드는 곳**: 시각은 SQL의 `DEFAULT`가 아니라 서버 코드의 함수 하나(`utc_now()`)에서 만들어 매개변수로 넘깁니다. 테스트에서 시계를 바꿔 끼울 수 있고, 한 트랜잭션 안의 모든 행이 같은 시각을 갖습니다. Python에서는 `datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")`입니다.
- **SQL에서 다룰 때**: SQLite의 `strftime('%Y-%m-%dT%H:%M:%fZ', 'now')`가 같은 형식을 만들고, 날짜 함수가 이 형식을 그대로 읽습니다(예: `strftime('%Y-%m-%dT%H:%M:%fZ', closed_at, '+30 days')`).

### ID와 주소용 코드

- **내부 ID**: 모든 테이블의 기본 키는 `INTEGER PRIMARY KEY`(rowid)입니다. 외래 키와 인덱스가 작고 빠릅니다.
- **주소에는 무작위 값만**: 화면 주소에 들어가는 값은 정수 ID가 아니라 별도 컬럼의 무작위 문자열입니다(아래 "식별자와 비밀값 형식").
- **API의 항목 ID**: 질문·묶음·답변의 정수 ID는 API 경로와 응답에 나갑니다. 그래서 이 ID로 읽거나 쓰는 SQL은 반드시 `class_id` 조건을 함께 겁니다. 다른 클래스의 ID를 넣은 요청은 0행이 되어 404로 끝납니다.
- **AUTOINCREMENT**: `classes`, `questions`, `clusters`, `answers`, `materials`, `sections`에만 붙입니다. 기본 rowid는 가장 큰 ID의 행이 지워지면 그 번호를 다시 씁니다. 화면이 기억하고 있는 ID가 다른 행을 가리키게 되면, 낡은 화면의 "승인" 요청이 새로 생긴 다른 답변에 적용되거나, 삭제된 클래스의 SSE 구독이 새 클래스의 이벤트를 받을 수 있습니다. AUTOINCREMENT는 한 번 쓴 번호를 다시 쓰지 않습니다.

### 클래스 경계를 외래 키로 지키기

클래스에 속한 테이블은 모두 `class_id`를 직접 갖습니다. 같은 클래스 안의 다른 행을 가리킬 때는 `(class_id, 부모 id)` 복합 외래 키를 쓰고, 부모 테이블에는 `UNIQUE (class_id, id)`를 둡니다.

- **효과**: A 클래스 참여자가 B 클래스 질문에 공감하거나, AI 결과가 다른 클래스의 묶음 ID를 가리키는 일이 코드 검사 없이 DB에서 막힙니다. 공감은 사전 조회 없이 INSERT 한 번으로 끝나고, 다른 클래스의 질문 ID면 외래 키 오류가 납니다.
- **부수 효과**: 모든 테이블을 `class_id`로 바로 거르고 지울 수 있고, `UNIQUE (class_id, id)` 인덱스가 "클래스별 개수 세기"에도 쓰입니다.
- **주의**: SQLite는 복합 외래 키에 `ON DELETE SET NULL`을 걸면 `class_id`까지 NULL로 만들려다 실패합니다. 그래서 `questions.cluster_id`와 `answers.cluster_id`에는 삭제 동작을 주지 않았습니다(기본값 `NO ACTION`). 질문이나 답변이 남아 있는 묶음은 지울 수 없고, 클래스를 지울 때는 양쪽이 같은 문장 안에서 함께 지워지므로 문제가 없습니다.

## 식별자와 비밀값 형식

| 값 | 쓰는 곳 | 형식 | 무작위 크기 | DB에 저장 |
| --- | --- | --- | --- | --- |
| 클래스 ID | `/admin/<클래스ID>` | 소문자 base32 16자 | 80비트 | 원문(`classes.public_id`) |
| 입장 코드 | `/j/<입장코드>`, QR | 소문자 base32 10자 | 50비트 | 원문(`classes.entry_code`) |
| 발표 코드 | `/show/<발표코드>` | 소문자 base32 12자 | 60비트 | 원문(`classes.show_code`) |
| 관리자 토큰 | 관리 링크의 `#` 뒤 | `secrets.token_urlsafe(32)`, 43자 | 256비트 | SHA-256 해시(16진수 64자) |
| 관리 세션 값 | 관리 화면 쿠키 | 위와 같음 | 256비트 | SHA-256 해시 |
| 강사용 QR 코드 | 강사용 QR | 위와 같음 | 256비트 | SHA-256 해시 |
| 참여자 쿠키 값 | 참여자 쿠키 | 위와 같음 | 256비트 | SHA-256 해시 |

- **base32 글자**: `0123456789abcdefghjkmnpqrstvwxyz`(Crockford base32의 소문자). 헷갈리는 `i`, `l`, `o`와 `u`를 뺐습니다. `secrets.choice`로 한 글자씩 뽑습니다. 주소로 받은 코드는 소문자로 바꾼 뒤 조회합니다.
- **길이가 서로 다른 이유**: 입장 코드는 QR에 담기고 손으로 칠 수도 있어 가장 짧게 했습니다. QR은 내용이 짧을수록 칸이 커져 강의실 뒤에서도 잘 찍힙니다. 발표 코드와 클래스 ID는 손으로 칠 일이 없어 더 길게 했습니다. 길이가 다르면 CHECK가 "다른 종류의 코드를 잘못된 컬럼에 넣는 실수"도 잡습니다.
- **입장 코드 50비트**: 진행 중인 클래스가 10개일 때 무작위로 맞히려면 평균 수십조 번 시도해야 합니다. 온라인 추측으로는 불가능한 크기입니다. 없는 코드 조회가 반복될 때의 속도 제한은 앱이 IP를 다루지 않는 방식으로 M1-3에서 둡니다. 터널 뒤에서는 앱이 방문자 IP를 보지 않으므로 Cloudflare의 속도 제한 규칙을 씁니다([아키텍처](architecture.md#남용-방지-한도)).
- **코드끼리 관계없음**: 세 코드는 각각 따로 뽑습니다. 발표 화면 주소는 프로젝터에 비칠 수 있으므로, 발표 코드를 알아도 입장 코드나 클래스 ID를 알아낼 수 없어야 합니다. 발표 코드가 알려져도 볼 수 있는 것은 승인된 답변뿐입니다.
- **해시**: 토큰은 256비트 무작위 값이라 사전 대입이 불가능하므로, 비밀번호용 느린 해시(bcrypt, argon2) 대신 SHA-256을 씁니다. 해시 컬럼에 UNIQUE 인덱스를 두어 요청마다 한 번의 조회로 찾습니다. 느린 해시는 요청마다 e2-micro의 CPU를 쓰고 인덱스 조회도 못 합니다.
- **충돌**: 코드 컬럼은 UNIQUE입니다. INSERT가 UNIQUE 오류로 실패하면 새 값을 뽑아 다시 시도합니다.
- **서버 소유자 비밀값**: 클래스 생성 권한을 지키는 값은 `.env`에만 두고 DB에 넣지 않습니다.

## 테이블 정의

아래 `CREATE` 문을 적힌 순서대로 실행하면 전체 스키마가 됩니다.

### classes: 클래스

클래스 하나가 강의 한 번입니다. 주소용 코드, 설정, SSE 버전 번호, 수명(만료·종료·삭제 예정)을 갖습니다.

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `public_id`, `entry_code`, `show_code` | 주소용 무작위 코드. 형식은 위 표. 예: `p9d2k7m4x8q3w6ta`, `7k3m9x2pqd`, `h4n8w2c6t0zr` |
| `admin_token_hash` | 클래스별 관리자 토큰의 SHA-256. 토큰은 클래스당 하나라 별도 테이블 없이 컬럼으로 둠. 토큰을 다시 발급하면 이 값을 바꾸고 그 클래스의 `admin_sessions`와 `admin_handoff_codes`를 지움 |
| `title`, `starts_at`, `expected_participants` | 기획서의 "클래스 생성(제목, 일시, 예상 인원)". 일시와 인원은 안내용이라 비워 둘 수 있음 |
| `allow_nickname` | 기획서의 "익명/실명 허용". 1이면 참여자가 닉네임을 정하고 질문마다 표시 여부를 고름. 0이면 모두 익명. 로그인이 없어 실명을 확인할 수 없으므로 "실명 필수"는 두지 않음 |
| `top_n` | 질의응답 때 보여 줄 묶음 개수 |
| `version` | SSE 버전 번호. 화면에 보이는 변경이 생길 때마다 같은 트랜잭션에서 1 올림(아래 "주요 쓰기 흐름") |
| `materials_changed_at` | 자료가 추가·변경·삭제된 마지막 시각. "강사님께 넘김" 뒤에 자료가 바뀌었는지 AI 작업이 판단하는 데 씀 |
| `entry_expires_at` | 입장 링크 만료 시각. 참여자 쪽 요청은 모두 `entry_expires_at > :now`일 때만 받음 |
| `closed_at` | 종료 시각. 진행 중이면 NULL |
| `delete_after` | 자동 삭제 예정 시각. 종료할 때 `closed_at + 보관 기간`으로 채움 |

- **입장 가능 조건은 컬럼 하나**: 입장 링크가 유효한지는 `entry_expires_at > :now` 하나로 판정합니다. 종료하면 `closed_at`과 함께 `entry_expires_at`도 그 시각으로 당기므로(두 번째 CHECK), "종료됐는데 링크는 살아 있는" 상태가 생기지 않습니다. 상태 컬럼을 따로 두지 않은 이유입니다.
- **종료를 잊은 클래스**: `entry_expires_at`은 NOT NULL이라 모든 클래스에 만료 시각이 있습니다. 만료 시각이 지났는데 `closed_at`이 비어 있는 클래스는 자동 삭제 작업이 종료 처리해, 보관 기간이 반드시 흐르기 시작하게 합니다(M4-1).
- **삭제 예정 시각을 행에 저장**: 설정값으로 매번 계산하지 않고 행에 적어 둡니다. 보관 기간 설정을 바꿔도 이미 종료한 클래스의 약속이 바뀌지 않고, 삭제 작업은 `delete_after <= :now`만 보면 됩니다.
- **코드와 해시를 같은 테이블에 두는 것**: 공개 화면도 `classes`를 읽지만 코드로 한 행을 찾아 필요한 컬럼만 고릅니다. `SELECT *`는 쓰지 않습니다. 해시가 새어도 256비트 토큰을 되찾을 수는 없습니다.

### admin_sessions: 관리 화면 세션

관리 화면 쿠키에는 관리자 토큰이 아니라 서버가 새로 만든 세션 값을 담고, 이 테이블에 해시를 저장합니다.

```sql
CREATE TABLE admin_sessions (
    id          INTEGER PRIMARY KEY,
    class_id    INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    token_hash  TEXT    NOT NULL UNIQUE CHECK (length(token_hash) = 64),
    created_via TEXT    NOT NULL CHECK (created_via IN ('token', 'handoff')),
    created_at  TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    expires_at  TEXT    NOT NULL CHECK (expires_at GLOB '????-??-??T??:??:??.???Z')
) STRICT;

CREATE INDEX admin_sessions_by_class ON admin_sessions (class_id);
```

- **세션을 저장하는 이유**: 강사용 QR로 들어온 휴대폰에는 관리자 토큰 원문을 줄 수 없습니다(서버도 해시만 가짐). 그래서 기기마다 따로 발급한 값이 필요하고, 저장해 두어야 기기별로 끊거나 토큰 재발급 때 한꺼번에 무효로 만들 수 있습니다.
- **`created_via`**: 관리 링크의 토큰으로 만든 세션(`token`)인지, 강사용 QR로 만든 세션(`handoff`)인지 구분합니다. 관리 화면에서 "휴대폰 연결 끊기"를 만들 때 씁니다.
- **검증**: 관리 API와 관리 SSE는 요청마다 `SELECT class_id FROM admin_sessions WHERE token_hash = :hash AND expires_at > :now`로 확인하고, 주소의 클래스 ID와 같은 클래스인지 봅니다.
- **마지막 사용 시각은 없음**: 읽기 요청마다 쓰기가 생기지 않도록 두지 않았습니다. 수명은 발급할 때 정합니다.

### admin_handoff_codes: 강사용 QR의 1회용 코드

```sql
CREATE TABLE admin_handoff_codes (
    class_id   INTEGER PRIMARY KEY REFERENCES classes (id) ON DELETE CASCADE,
    code_hash  TEXT    NOT NULL UNIQUE CHECK (length(code_hash) = 64),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    expires_at TEXT    NOT NULL CHECK (expires_at GLOB '????-??-??T??:??:??.???Z')
) STRICT;
```

- **클래스당 한 행**: 기본 키가 `class_id`입니다. 새 QR을 띄우면 `INSERT OR REPLACE`로 앞의 코드를 덮어써, 가장 최근에 띄운 QR 하나만 유효합니다. 예전 QR 사진은 쓸 수 없습니다.
- **1회용**: 사용은 `DELETE ... WHERE code_hash = :hash AND expires_at > :now RETURNING class_id` 한 문장입니다. 행이 돌아오면 같은 트랜잭션에서 세션을 만들고, 돌아오지 않으면 거절합니다. 두 기기가 동시에 같은 코드를 내도 한쪽만 성공합니다.

### participants: 참여자

로그인이 없으므로, 브라우저 쿠키의 무작위 값으로 참여자를 구분합니다.

```sql
CREATE TABLE participants (
    id         INTEGER PRIMARY KEY,
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    token_hash TEXT    NOT NULL UNIQUE CHECK (length(token_hash) = 64),
    nickname   TEXT    CHECK (length(nickname) BETWEEN 1 AND 20),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id)
) STRICT;
```

- **클래스마다 새 참여자**: 같은 브라우저라도 클래스가 다르면 다른 행, 다른 쿠키 값입니다. 여러 강의에 걸쳐 한 사람을 따라갈 수 있는 값을 만들지 않습니다.
- **식별 정보 없음**: IP, User-Agent, 기기 정보 컬럼이 없습니다. 저장하는 것은 쿠키 값의 해시와 닉네임뿐입니다.
- **만드는 시점**: 입장 화면에서 닉네임 또는 익명을 고르고 들어올 때 만듭니다. 접속 인원은 SSE 구독자 수로 세므로(아키텍처 문서) 이 테이블과 무관합니다.
- **참여자 수 상한**: 쿠키를 지우고 다시 들어오면 행이 늘어나므로, 클래스별 행 수에 상한을 둡니다. `UNIQUE (class_id, id)` 인덱스로 셉니다.

### questions: 질문

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `participant_id` | 작성자. 속도 제한과 "내 질문" 표시에만 씀. 어떤 화면에도 내보내지 않음 |
| `cluster_id` | AI가 배정한 묶음. NULL이면 아직 AI가 처리하지 않은 질문. 관리 화면만 읽음 |
| `body` | 질문 원문. DB 상한 1,000자, API 한도는 설정(가정 300자) |
| `author_name` | 화면에 보일 이름. 질문을 쓸 때의 닉네임을 복사해 둠. 익명으로 쓰면 NULL |

- **승인 상태가 없음**: 질문 원문은 참여자끼리 처음부터 공개합니다(아키텍처 문서의 공개 범위). 상태 컬럼을 두지 않습니다.
- **이름을 복사해 두는 이유**: 질문 목록을 만들 때 `participants`를 조인하지 않게 하려는 것입니다. 조인해서 닉네임을 가져오는 구조면, 익명 여부 조건을 한 번 빠뜨리는 것만으로 익명 질문에 닉네임이 붙어 나갑니다. 익명 질문의 작성자는 관리 화면에도 보여 주지 않습니다.
- **질문은 묶음 하나에만**: 묶기는 중복 제거이므로 한 질문이 여러 묶음에 들어가지 않습니다. 연결 테이블 대신 컬럼 하나로 충분합니다.
- **쓴 뒤에는 `cluster_id`만 바뀜**: `questions_content_is_frozen` 트리거가 원문, 표시 이름, 작성자, 소속 클래스, 작성 시각의 UPDATE를 모두 거부합니다. 질문 원문은 승인 없이 참여자에게 나가는 값이라, AI 작업이 원문을 요약문으로 덮어쓰면 AI가 만든 문장이 승인 없이 공개됩니다. AI가 질문 행에 쓸 수 있는 것은 묶음 배정뿐이고, 고칠 수 없으므로 질문은 "쓰기"와 "지우기"만 있습니다. 나중에 질문 수정 기능을 만들면 이 트리거를 고칩니다.
- **`cluster_id IS NULL`이 "처리 대기"**: AI 작업은 이 조건으로 새 질문이 있는지 판단합니다. 별도의 처리 표시 컬럼이 없어 서버가 재시작돼도 상태가 어긋나지 않습니다. 그래서 AI는 처리한 질문을 반드시 어떤 묶음에 넣습니다(혼자인 묶음도 허용).
- **인덱스**: `questions_by_participant`는 참여자별 속도 제한과 "내 질문" 조회, `questions_by_cluster`는 묶음별 질문과 아직 안 묶인 질문 조회, `UNIQUE (class_id, id)`는 클래스 전체 목록과 총 질문 수에 씁니다.

### likes: 공감

```sql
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
```

- **중복 방지**: 기본 키 `(question_id, participant_id)`가 한 사람의 공감을 질문당 하나로 막습니다. 아키텍처 문서의 "공감 UNIQUE 제약"에 해당합니다.
- **`WITHOUT ROWID`**: 이 테이블은 기본 키로만 찾으므로 rowid를 없애 인덱스 하나를 줄였습니다. 기본 키가 `question_id`로 시작해 질문별 공감 수 세기가 인덱스 범위 조회 한 번입니다.
- **공감 수는 저장하지 않음**: `questions`에 숫자를 따로 두지 않고 조회할 때 셉니다. 공감 행이 곧 공감 수라서 숫자가 어긋날 수 없고, 공감 취소는 DELETE 한 번입니다. 강의 한 번의 규모(질문 수백 개, 공감 수천 개)에서는 세는 비용이 무시할 만합니다.
- **`likes_by_participant`**: "내가 공감한 질문" 조회에 씁니다.

### question_feed: 참여자와 관리 화면이 읽는 질문 목록(뷰)

```sql
CREATE VIEW question_feed AS
SELECT q.id,
       q.class_id,
       q.body,
       q.author_name,
       q.created_at,
       (SELECT COUNT(*) FROM likes AS l WHERE l.question_id = q.id) AS like_count
FROM questions AS q;
```

- **빠진 컬럼이 핵심**: `participant_id`와 `cluster_id`가 없습니다. 참여자 화면은 이 뷰만 읽으므로, 작성자를 잇는 값과 AI 묶음 정보가 참여자에게 나갈 수 없습니다.
- 공감 수 계산을 한곳에 두어 화면마다 다르게 세는 일이 없게 합니다.

### materials: 강의 자료

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `title` | 화면과 근거 표시에 쓰는 이름. 기본값은 파일 이름 |
| `format` | `md` 또는 `txt`. 강의 자료는 텍스트만 받는다는 원칙을 CHECK로 고정 |
| `source_type`, `source_url` | 올린 파일인지 URL로 가져온 것인지. URL 자료만 "다시 불러오기" 대상 |
| `content` | 원문 전체. 분할 규칙이 바뀌어도 다시 올리지 않고 섹션을 새로 만들 수 있고, AI 요청에 자료를 항상 같은 내용·순서로 넣을 수 있음 |
| `content_hash` | 원문의 SHA-256. 다시 불러왔을 때 내용이 그대로면 섹션을 건드리지 않음 |
| `byte_size` | UTF-8 바이트 수. 파일 크기 상한과 클래스별 총량 상한 계산에 씀 |
| `fetched_at` | 마지막으로 내용을 받아 온 시각. 내용이 같아도 갱신. 강의 전 점검에서 "방금 확인함"을 보여 줌 |
| `updated_at` | 내용이 실제로 바뀐 마지막 시각 |

- **같은 URL은 한 번만**: 부분 UNIQUE 인덱스가 한 클래스에 같은 URL을 두 번 등록하는 것을 막습니다.
- **URL 검사**: DB는 `https://`로 시작하는지만 봅니다. 허용 도메인과 리다이렉트 규칙은 아키텍처 문서대로 코드에서 검사합니다(M2-2).
- **순서**: 자료는 `id` 순서로 다룹니다. 순서가 고정이어야 AI 요청 앞부분이 같아져 프롬프트 캐시가 유지됩니다.

### sections: 자료 섹션

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `position` | 자료 안에서의 순서(1부터) |
| `level` | 제목 단계. `#`은 1, `##`는 2. 첫 제목 앞의 글과 TXT 자료 전체는 0 |
| `title` | 제목 줄의 글. `level` 0이면 빈 문자열 |
| `heading_path` | 상위 제목을 이은 경로. 예: `설치 > 사전 준비`. 근거 표시에 그대로 씀 |
| `body` | 제목 줄을 뺀 본문. `###` 이하의 작은 제목은 본문에 포함 |

- **분할 기준**: M2-3이 `#`과 `##`에서 나눕니다. `level`을 6까지 받게 해 두어, 나중에 더 깊은 제목에서 나누기로 해도 스키마를 바꾸지 않습니다.
- **다시 불러오기**: 내용이 바뀐 자료는 한 트랜잭션에서 섹션을 모두 지우고 새로 넣습니다. 섹션을 하나씩 비교해 고치지 않습니다. 근거 표시는 아래 `answer_sections`가 이름을 복사해 두므로 깨지지 않습니다.
- **인덱스**: UNIQUE 인덱스가 "클래스의 모든 섹션을 자료·순서대로"(M3-1 근거 검색)와 외래 키 확인에 함께 쓰입니다.

### clusters: AI 묶음

AI가 비슷한 질문을 묶은 결과입니다. AI의 작업 영역이고, 관리 화면만 읽습니다.

```sql
CREATE TABLE clusters (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id   INTEGER NOT NULL REFERENCES classes (id) ON DELETE CASCADE,
    title      TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
    created_at TEXT    NOT NULL CHECK (created_at GLOB '????-??-??T??:??:??.???Z'),
    updated_at TEXT    NOT NULL CHECK (updated_at GLOB '????-??-??T??:??:??.???Z'),
    UNIQUE (class_id, id)
) STRICT;
```

- **`title`**: AI가 쓴 대표 질문 요약. AI가 묶음을 다시 정리할 때 바꿀 수 있습니다.
- **`updated_at`**: 제목이나 속한 질문이 바뀐 마지막 시각. 초안을 만든 뒤 묶음이 달라졌는지 판단하는 데 씁니다.
- **상태 컬럼이 없음**: 묶음은 어떤 상태에서도 공개되지 않습니다. 공개되는 것은 `answers`에 복사되어 강사가 승인한 문구뿐입니다(아래).
- **우선순위는 저장하지 않음**: 공감 수와 묶음 크기로 조회할 때 계산합니다(M2-6). 공감이 눌릴 때마다 묶음 행을 고치지 않아도 됩니다.
- **지워지는 경우**: 질문도 답변도 없는 빈 묶음만 지웁니다. 질문이나 답변이 있으면 외래 키가 삭제를 막습니다.

### answers: 답변(승인 단위)

묶음 하나에 답변 행 하나입니다. 이 행이 "대표 질문 문구 + 답변 본문"을 함께 갖고, 강사는 이 행을 승인합니다.

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `status` | `draft`(초안), `handed_off`(강사님께 넘김), `approved`(승인, 공개 중). 전이는 아래 "상태와 전이" |
| `question_text` | 공개될 대표 질문 문구. 처음에는 묶음 제목을 복사하고, 강사가 고칠 수 있음 |
| `body` | 답변 본문. `handed_off`일 때만 빈 문자열(첫 번째 CHECK) |
| `revision` | 문구, 본문, 상태, 근거 섹션 중 무엇이든 바뀌면 올라가는 번호. 수정·승인 요청은 화면이 본 `revision`을 함께 보냄. 근거가 바뀔 때는 트리거가 올리므로 1보다 크게 뛸 수 있고, 화면은 같은지만 비교함 |
| `generated_at` | AI가 이 내용을 만든 시각. 강사가 직접 쓴 답변이면 NULL |
| `edited_at` | 강사가 내용을 고치거나 승인을 취소한 마지막 시각. NULL이 아니면 AI가 덮어쓰지 않음 |
| `approved_at` | 승인 시각. `approved`일 때만 값이 있음(두 번째 CHECK). 공개 화면의 정렬 기준 |

- **대표 질문을 이 행에 복사해 두는 이유**: 묶음 제목은 AI가 나중에 바꿀 수 있습니다. 공개 화면이 묶음 제목을 읽으면 승인 뒤에 바뀐 문구가 승인 없이 나갑니다. 공개되는 문구를 승인 대상 행에 두면, 강사가 본 문구와 공개되는 문구가 항상 같습니다.
- **`revision`이 막는 것**: 노트북에서 초안을 고치는 사이 휴대폰이 예전 화면에서 승인을 누르는 경우입니다. `status = 'draft'` 조건만으로는 휴대폰 사용자가 보지 못한 문구가 승인됩니다. 승인 UPDATE에 `revision = :본_값`을 함께 걸어 "강사가 본 그 내용"만 승인되게 합니다. 강사가 보는 것은 문구·본문·근거 표시를 합친 화면이므로, 근거 섹션만 바뀌어도 `revision`이 달라집니다.
- **묶음당 한 행**: `cluster_id`가 UNIQUE입니다. 답변 행이 없는 묶음은 "아직 AI가 초안을 만들지 않은 묶음"입니다. 수정 이력은 보관하지 않고 `revision` 숫자만 올립니다.

### answer_sections: 답변의 근거 섹션

```sql
CREATE TABLE answer_sections (
    answer_id      INTEGER NOT NULL REFERENCES answers (id) ON DELETE CASCADE,
    position       INTEGER NOT NULL CHECK (position >= 1),
    section_id     INTEGER REFERENCES sections (id) ON DELETE SET NULL,
    material_title TEXT    NOT NULL,
    heading_path   TEXT    NOT NULL,
    PRIMARY KEY (answer_id, position)
) STRICT, WITHOUT ROWID;

CREATE INDEX answer_sections_by_section ON answer_sections (section_id);
```

- **이름을 복사해 두는 이유**: 자료를 다시 불러오면 섹션 행이 새로 만들어집니다. 승인한 답변의 "근거: 설치 > 사전 준비" 표시는 승인할 때의 이름 그대로 남아야 하므로 `material_title`과 `heading_path`를 복사합니다. `section_id`는 관리 화면에서 섹션 원문을 열어 보는 용도이고, 섹션이 사라지면 NULL이 됩니다.
- **같은 클래스의 섹션만**: 근거는 `sections`에서 `class_id` 조건으로 골라 넣는 `INSERT ... SELECT`로 만듭니다(아래 쓰기 흐름). AI가 없는 섹션 ID를 돌려주면 행이 만들어지지 않습니다.
- **승인된 답변의 근거는 고정**: 답변이 `approved`인 동안에는 이 테이블의 행을 넣거나 고치거나 지울 수 없습니다(아래 트리거).
- **공개 화면은 이 테이블과 `sections`를 읽지 않음**: 아래 뷰만 읽습니다.

### 승인 원칙을 지키는 트리거

강사가 승인하는 것은 대표 질문 문구, 답변 본문, 근거 표시를 합친 화면 전체입니다. 아래 트리거 여섯 개는 그 전체가 승인된 뒤에 바뀌지 않게 하고, 승인 전에 바뀌면 `revision`이 달라지게 합니다. 질문 원문을 고정하는 일곱 번째 트리거는 위 `questions` 절에 있습니다.

```sql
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
```

- **승인 상태로 들어가는 길은 하나**: 답변을 `approved`로 만들 수 있는 문장은 "`draft`인 행을 고치는 UPDATE"뿐입니다. 처음부터 승인 상태로 넣거나 "강사님께 넘김"에서 바로 승인하는 문장은 DB가 거부합니다.
- **공개 중인 답변 행은 통째로 고정**: `approved`인 채로 남는 UPDATE는 어떤 컬럼이든 거부합니다. 문구와 본문뿐 아니라 정렬 기준인 `approved_at`, 소속을 정하는 `class_id`와 `cluster_id`도 바뀌지 않습니다. 승인된 행에 할 수 있는 일은 승인 취소(`draft`로 되돌리기)와 삭제뿐이고, 고치려면 승인을 취소한 뒤 다시 승인합니다. AI 작업의 버그가 공개 중인 답변을 덮어쓰는 일도 여기서 막힙니다.
- **공개 중인 답변의 근거도 고정**: 답변이 `approved`이면 그 답변의 `answer_sections` 행을 INSERT, UPDATE(공개되는 컬럼), DELETE하는 문장이 모두 거부됩니다. `INSERT OR REPLACE`와 `INSERT OR IGNORE`도 거부됩니다. `AFTER` 트리거의 `RAISE(ABORT)`는 그 문장이 한 변경을 모두 되돌립니다.
- **승인 전의 근거 변경은 `revision`을 올림**: 초안의 근거가 바뀌면 같은 트리거가 답변의 `revision`을 올립니다. 근거만 바꾸고 `revision`을 그대로 두는 코드가 생겨도, 예전 화면을 보고 누른 승인은 0행으로 끝납니다.

트리거가 지나가야 하는 경우와 막아야 하는 경우를 SQLite에서 실행해 확인한 결과입니다. `recursive_triggers`가 꺼진 기본 설정과 켠 설정에서 결과가 같습니다.

| 경우 | 결과 | 이유 |
| --- | --- | --- |
| 승인된 답변의 근거를 직접 INSERT·UPDATE·DELETE | 거부 | 부모 답변이 `approved`라 `RAISE(ABORT)` |
| 자료 다시 불러오기(섹션 행 삭제) | 통과. `section_id`만 NULL이 되고 근거 이름은 그대로 | `ON DELETE SET NULL`이 일으키는 UPDATE는 `section_id`만 바꿈. UPDATE 트리거는 공개되는 네 컬럼에만 걸려 있어 실행되지 않음. `section_id`는 뷰에 없는 컬럼 |
| 승인된 답변이 있는 클래스 삭제(자동 삭제) | 통과. 근거까지 모두 삭제 | SQLite는 부모 행을 먼저 지우고 연쇄 삭제를 실행함. 근거의 DELETE 트리거가 돌 때 부모 답변은 이미 없어 조건이 거짓 |
| 승인된 답변 행을 직접 삭제 | 통과. 근거도 함께 삭제 | 위와 같음. 공개 화면에서는 답변이 통째로 내려갈 뿐 승인 안 된 내용이 나가지 않음 |
| 승인 취소 뒤 근거 교체 | 통과. `revision`이 올라감 | 부모 답변이 `draft` |

- 트리거는 마지막 방어선입니다. 평소에는 쓰기 흐름의 조건부 문장이 0행으로 끝나므로 트리거 오류가 날 일이 없습니다. M3-3의 "승인 없는 공개 경로 차단 테스트"에서 일곱 트리거와 위 표의 경우를 직접 시험합니다.
- **DB가 판단할 수 없는 것**: "`draft`를 `approved`로 바꾸는 UPDATE를 누가 실행했는가"는 DB가 알 수 없습니다. 승인 UPDATE는 관리 API의 승인 함수 한 곳에만 두고, AI 작업 모듈이 그 함수를 부르지 않는다는 것은 모듈 구조와 M3-3 테스트로 지킵니다.

### published_answers, published_answer_sections: 공개 화면이 읽는 뷰

```sql
CREATE VIEW published_answers AS
SELECT id, class_id, question_text, body, approved_at
FROM answers
WHERE status = 'approved';

CREATE VIEW published_answer_sections AS
SELECT a.class_id, s.answer_id, s.position, s.material_title, s.heading_path
FROM answer_sections AS s
JOIN answers AS a ON a.id = s.answer_id
WHERE a.status = 'approved';
```

- **승인 조건을 스키마에 한 번만**: 아키텍처 문서는 "공개 화면의 SQL은 모두 승인됨 조건을 포함한다"고 정했습니다. 조건을 쿼리마다 쓰는 대신 뷰에 넣어, 발표·참여자 조회 코드가 조건을 빠뜨릴 수 없게 합니다.
- **내보내는 컬럼도 제한**: `cluster_id`, `revision`, `edited_at`, `generated_at`, `section_id`는 뷰에 없습니다.

### 공개 뷰의 컬럼별 고정 수단

공개 뷰 3개가 내보내는 컬럼마다 "승인 없이 값이 바뀔 수 있는가"를 따진 결과입니다.

| 뷰의 컬럼 | 바뀔 수 있는 경로 | 막는 수단 |
| --- | --- | --- |
| `published_answers`의 `question_text`, `body`, `approved_at`, `class_id`, `id` | 승인된 행의 UPDATE | `answers_approved_is_frozen`(행 전체) |
| `published_answers`에 행이 나타남 | 승인 상태로 INSERT, `draft`가 아닌 상태에서 승인 | `answers_no_insert_approved`, `answers_approve_only_from_draft` |
| `published_answer_sections`의 `answer_id`, `position`, `material_title`, `heading_path` | 승인된 답변의 근거 행 INSERT·UPDATE·DELETE | `answer_sections_guard_*` 3개 |
| `published_answer_sections`의 `class_id` | 답변 행에서 오는 값 | `answers_approved_is_frozen` |
| 승인 직전의 내용이 강사가 본 것과 다름 | 초안의 문구·본문·근거 변경 | 승인 UPDATE의 `revision` 조건. 근거 변경은 트리거가 `revision`을 올림 |
| `question_feed`의 `body`, `author_name`, `created_at`, `class_id`, `id` | 질문 행의 UPDATE(예: AI가 원문을 요약문으로 덮어씀) | `questions_content_is_frozen` |
| `question_feed`의 `like_count` | `likes` 행의 추가·삭제 | 막지 않음. 참여자가 누른 공감 그대로이고 AI가 쓰는 경로가 없음 |

질문 원문은 승인 대상이 아니지만 승인 없이 참여자에게 나가는 값이므로, "참여자가 쓴 그대로"라는 점을 고정했습니다. 행이 사라지는 것(답변·질문·클래스 삭제)은 어느 뷰에서도 막지 않습니다. 삭제는 공개된 것을 내릴 뿐이고, 자동 삭제가 그대로 동작해야 하기 때문입니다.

### ai_calls: AI 호출 기록

Claude API를 부를 때마다 한 행을 남깁니다. 사용량과 결과만 적고, 프롬프트와 응답 내용은 적지 않습니다.

```sql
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
```

| 컬럼 | 뜻과 이유 |
| --- | --- |
| `class_id` | 어느 클래스의 작업이었는지. 클래스가 삭제되면 NULL이 되고 행은 남음 |
| `purpose` | 호출 목적. `cluster`(묶기·요약), `answer`(답변 초안). 값 목록은 M2-1에서 늘릴 수 있도록 CHECK를 두지 않음 |
| `model` | 호출한 모델 ID |
| `outcome`, `error_code` | 성공, 거절(`stop_reason`이 `refusal`), 오류. `error_code`는 `timeout`, `rate_limit` 같은 짧은 코드만 |
| 토큰 컬럼 네 개 | API 응답의 사용량 그대로. 캐시 읽기·쓰기를 따로 적어 프롬프트 캐싱 효과를 확인 |
| `cost_micros` | 호출 시점의 단가로 계산한 비용(100만분의 1달러, 정수). 단가가 바뀌어도 과거 합계가 변하지 않고, 일일 상한 검사가 `SUM` 한 번 |
| `duration_ms` | 응답까지 걸린 시간 |

- **일일 상한**: `SELECT COALESCE(SUM(cost_micros), 0) FROM ai_calls WHERE created_at >= :오늘_시작`으로 계산합니다. 상한을 비용으로 둘지 토큰으로 둘지, 하루의 경계를 한국 시간으로 할지는 M2-4에서 정하며, 두 경우 모두 이 테이블로 계산할 수 있습니다.
- **클래스가 지워져도 남기는 이유**: 서버 전체의 비용 추이(M4-3)는 클래스 보관 기간보다 길게 봐야 합니다. 이 행에는 질문·답변·자료 내용이 없어 남겨도 보관 정책에 어긋나지 않습니다. 오래된 행은 자동 삭제 작업이 따로 지웁니다.
- **오류 문구**: `error_code`에는 예외 메시지 원문을 넣지 않습니다. 메시지에 질문 내용이 섞일 수 있기 때문입니다.

### ai_status, jobs: 백그라운드 작업 상태

```sql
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
```

- **`ai_status`**: 클래스별 AI 정리의 마지막 시작·성공·실패입니다. 관리 화면의 "AI 처리 상태(마지막 정리 시각, 실패 여부)"가 이 행을 읽습니다. 첫 실행 때 UPSERT로 만듭니다. 일일 상한에 걸려 건너뛴 경우는 `last_error_code = 'daily_cap'`으로 남깁니다.
- **`jobs`**: 클래스와 무관한 작업 자체의 생존 기록입니다. 이름은 `ai_organize`(AI 정리 순환), `purge`(자동 삭제)입니다. 아키텍처 문서의 작업 감시 래퍼가 시작·성공·실패 때 갱신하고, 헬스 체크와 운영 모니터링(M4-3)이 읽습니다.
- **두 테이블로 나눈 이유**: 클래스별 상태는 클래스와 함께 지워져야 하고(외래 키), 작업 생존 기록은 클래스가 없어도 있어야 합니다.
- **`classes`에 넣지 않은 이유**: 백그라운드 작업이 주기마다 쓰는 값을, 모든 요청이 읽는 클래스 행과 분리했습니다.
- **실패 여부 판정**: `consecutive_failures > 0`이면 "실패 중"입니다. 성공하면 0으로 되돌립니다.

## 상태와 전이

### 답변(`answers.status`)

| 값 | 뜻 | 공개 여부 |
| --- | --- | --- |
| (행 없음) | AI가 아직 초안을 만들지 않은 묶음 | 비공개 |
| `draft` | 초안. AI가 만들었거나 강사가 직접 씀. 승인 대기 | 비공개 |
| `handed_off` | 강사님께 넘김. 자료에 근거가 없어 AI가 답하지 않음. 본문 없음 | 비공개 |
| `approved` | 강사가 승인함. 참여자 화면과 발표 화면에 공개 중 | 공개 |

로드맵의 "초안 → 수정 → 승인 → 공개"는 다음과 같이 옮겼습니다. 수정은 상태가 아니라 `draft` 안에서 `revision`이 올라가는 동작이고, 공개는 `approved` 상태 그 자체입니다. 승인과 공개를 다른 상태로 나누지 않은 이유는 "택하지 않은 대안"에 적었습니다.

```mermaid
stateDiagram-v2
    [*] --> draft: AI 초안(근거 있음) / 강사가 직접 작성
    [*] --> handed_off: AI가 근거를 찾지 못함
    draft --> draft: 강사 수정 / AI 재생성(강사가 손대기 전)
    draft --> handed_off: 강사가 초안을 버림 / AI 재생성
    handed_off --> draft: 강사가 직접 작성 / AI 재생성(자료가 바뀐 뒤)
    draft --> approved: 강사 승인
    approved --> draft: 강사가 승인 취소
```

| 전이 | 누가 | UPDATE의 조건 | 함께 바뀌는 것 |
| --- | --- | --- | --- |
| 없음 → `draft` | AI | 유효한 근거 섹션이 1개 이상 | `generated_at`, 근거 행 |
| 없음 → `handed_off` | AI | 근거 없음 | `generated_at`, `body = ''` |
| 없음 → `draft` | 강사 | 직접 작성 | `edited_at` |
| `draft` → `draft`(수정) | 강사 | `status IN ('draft', 'handed_off') AND revision = :본_값` | `edited_at`, `revision + 1` |
| `handed_off` → `draft` | 강사 | 위와 같음(본문을 쓰면 초안이 됨) | `edited_at`, `revision + 1` |
| `draft` → `handed_off` | 강사 | `status = 'draft' AND revision = :본_값` | `body = ''`, `edited_at`, `revision + 1` |
| `draft` ↔ `handed_off`, `draft` → `draft`(재생성) | AI | `status IN ('draft', 'handed_off') AND edited_at IS NULL`. 근거 행을 바꾸는 문장에도 같은 조건 | `generated_at`, `revision` 증가, 근거 행 교체 |
| `draft` → `approved` | 강사만 | `status = 'draft' AND revision = :본_값` | `approved_at`, `revision + 1` |
| `approved` → `draft` | 강사만 | `status = 'approved'` | `approved_at = NULL`, `edited_at`, `revision + 1` |

- **AI가 할 수 없는 것**: `approved`로 바꾸기, `approved`인 답변과 그 근거 섹션 건드리기, 강사가 손댄(`edited_at`이 있는) 답변 건드리기, 질문 원문 고치기. `approved`인 답변과 근거, 질문 원문은 트리거와 조건이 함께 막고, 강사가 손댄 초안은 조건이 막습니다.
- **`approved`인 동안 고정되는 범위**: 답변 행 전체와 그 답변의 근거 섹션 행입니다. 근거 섹션은 `approved`가 아닌 동안에만 바꿀 수 있고, 바꾸면 `revision`이 올라갑니다. 승인을 취소하면 다시 바꿀 수 있습니다.
- **허용하지 않는 전이**: `handed_off` → `approved`(본문 없이 승인), 없음 → `approved`, `approved` → `handed_off`. 강사가 넘김 항목에 답하려면 본문을 써서 `draft`로 만든 뒤 승인합니다. 수정과 승인을 한 요청으로 받는 것은 가능합니다(한 트랜잭션에서 수정 UPDATE 뒤 승인 UPDATE).
- **AI 초안에는 근거가 필수**: AI 결과는 유효한 근거 섹션이 하나 이상 있을 때만 `draft`로 저장하고, 없으면 `handed_off`로 저장합니다. "자료 밖 질문은 AI가 답하지 않는다"는 원칙을 저장 단계에서 한 번 더 지킵니다.

### 클래스의 수명

| 구간 | 조건 | 참여자 화면 | 관리·발표 화면 |
| --- | --- | --- | --- |
| 진행 중 | `entry_expires_at > :now` | 입장, 질문, 공감 가능 | 사용 가능 |
| 종료 | `closed_at IS NOT NULL`(이때 `entry_expires_at <= closed_at`) | 열리지 않음 | 사용 가능(승인, 기록 확인) |
| 삭제됨 | `delete_after <= :now`가 되어 행이 삭제됨 | 없음 | 없음 |

- **종료**: 강사가 누르면 `closed_at = :now`, `entry_expires_at = MIN(entry_expires_at, :now)`, `delete_after = :now + 보관 기간`을 한 UPDATE로 채웁니다.
- **다시 열기**: `closed_at`과 `delete_after`를 NULL로, `entry_expires_at`을 미래 시각으로 되돌리면 같은 입장 코드가 다시 유효합니다.
- **만료 시각만 지난 경우**: 자동 삭제 작업이 `closed_at IS NULL AND entry_expires_at <= :now`인 클래스를 종료 처리합니다.

### AI 처리 대기 판단

진행 상태를 따로 적어 두지 않고, 데이터에서 할 일을 읽습니다. 서버가 재시작돼도 같은 결과가 나옵니다.

| 할 일 | 조건 |
| --- | --- |
| 묶을 질문이 있음 | `questions.cluster_id IS NULL`인 행이 있음 |
| 초안이 없는 묶음 | `answers` 행이 없는 `clusters` |
| 초안을 다시 만들 수 있는 묶음 | `answers.edited_at IS NULL`이고 `status`가 `draft`나 `handed_off`이며, `generated_at`이 `clusters.updated_at` 또는 `classes.materials_changed_at`보다 앞섬 |

어떤 묶음까지 초안을 만들지(전부 또는 상위 N개), 다시 만들지 여부는 M2-1과 M3-2에서 정합니다.

## 화면별 조회 범위

공개 범위는 발표 ⊂ 참여자 ⊂ 관리입니다. 조회 모듈을 화면별로 나누고(아키텍처 문서), 각 모듈이 읽을 수 있는 테이블과 뷰를 아래로 한정합니다.

| 대상 | 발표 | 참여자 | 관리 |
| --- | --- | --- | --- |
| `classes` | `show_code`로 찾은 한 행의 `id`, `title` | `entry_code`로 찾고 `entry_expires_at > :now`인 한 행의 `id`, `title`, `allow_nickname` | 세션의 `class_id`로 찾은 한 행 전체(`admin_token_hash` 제외) |
| `published_answers`, `published_answer_sections` | 읽음 | 읽음 | 읽음 |
| `question_feed` | 읽지 않음 | 읽음 | 읽음 |
| `questions`, `likes` | 읽지 않음 | 본인 것만(`participant_id = :나`), ID만 | 읽음(`participant_id`는 내보내지 않음) |
| `participants` | 읽지 않음 | 본인 행만 | 개수만 |
| `clusters`, `answers`, `answer_sections` | 읽지 않음 | 읽지 않음 | 읽음 |
| `materials`, `sections` | 읽지 않음 | 읽지 않음 | 읽음 |
| `ai_status`, `ai_calls` | 읽지 않음 | 읽지 않음 | 읽음 |
| `admin_sessions`, `admin_handoff_codes` | 읽지 않음 | 읽지 않음 | 인증 모듈만 |

- **검사할 수 있는 규칙**: 발표용·참여자용 조회 모듈의 SQL에서 `FROM`과 `JOIN` 뒤에 올 수 있는 이름은 위 표에 "읽음"으로 적힌 것뿐입니다. 발표용은 `classes`와 `published_`로 시작하는 뷰 둘, 참여자용은 여기에 `question_feed`, `questions`, `likes`, `participants`가 더해집니다. `clusters`, `answers`, `answer_sections`, `materials`, `sections`와 `ai_`, `admin_`으로 시작하는 테이블은 두 모듈에 나오지 않습니다. M3-3에서 이 규칙을 소스 검사 테스트로 만들 수 있습니다.
- **질문과 답변의 연결은 공개하지 않음**: 어떤 질문이 어떤 답변으로 묶였는지는 AI가 만든 정보이고 승인 대상이 아닙니다. 참여자 화면은 질문 목록과 승인된 답변 목록을 따로 보여 줍니다.

### 발표 화면

```sql
SELECT id, title FROM classes WHERE show_code = :show_code;

SELECT id, question_text, body, approved_at
FROM published_answers
WHERE class_id = :class_id
ORDER BY approved_at, id;

SELECT answer_id, position, material_title, heading_path
FROM published_answer_sections
WHERE class_id = :class_id
ORDER BY answer_id, position;
```

### 참여자 화면

모든 참여자에게 같은 부분과 사람마다 다른 부분을 나눕니다. 같은 부분은 클래스 버전마다 한 번만 만들어 메모리에 두고 재사용합니다(아키텍처 문서의 CPU 대책). 사람마다 다른 부분은 ID 목록뿐이라 작습니다.

```sql
-- 모두에게 같은 부분: 질문 목록과 공개된 답변(발표 화면과 같은 쿼리)
SELECT id, body, author_name, created_at, like_count
FROM question_feed
WHERE class_id = :class_id
ORDER BY id;

-- 사람마다 다른 부분: 내가 공감한 질문, 내가 쓴 질문
SELECT question_id FROM likes WHERE class_id = :class_id AND participant_id = :participant_id;
SELECT id FROM questions WHERE participant_id = :participant_id;
```

### 관리 화면

```sql
-- 현황: 질문 수, 참여자 수, 승인 대기 수, 넘김 수
SELECT
    (SELECT COUNT(*) FROM questions    WHERE class_id = :class_id) AS question_count,
    (SELECT COUNT(*) FROM participants WHERE class_id = :class_id) AS participant_count,
    (SELECT COUNT(*) FROM answers WHERE class_id = :class_id AND status = 'draft')      AS draft_count,
    (SELECT COUNT(*) FROM answers WHERE class_id = :class_id AND status = 'handed_off') AS handed_off_count;

-- 묶음 목록과 우선순위(공감 수 + 묶음 크기). 가중치는 M2-6에서 확정
SELECT c.id, c.title, a.id AS answer_id, a.status, a.revision,
       (SELECT COUNT(*) FROM questions AS q
         WHERE q.class_id = c.class_id AND q.cluster_id = c.id) AS question_count,
       (SELECT COUNT(*) FROM likes AS l
          JOIN questions AS q ON q.id = l.question_id
         WHERE q.class_id = c.class_id AND q.cluster_id = c.id) AS like_count
FROM clusters AS c
LEFT JOIN answers AS a ON a.cluster_id = c.id
WHERE c.class_id = :class_id
ORDER BY question_count + like_count DESC, c.id;
```

상위 N개는 이 결과의 앞 `top_n`행이고, 나머지가 "그 밖의 묶음"입니다. "강사님께 넘김" 목록은 `a.status = 'handed_off'`인 행입니다. 접속 인원은 DB가 아니라 브로드캐스터의 구독자 수에서 읽습니다.

### SSE 채널별 이벤트

| 변경 | 발표 채널 | 참여자 채널 | 관리 채널 |
| --- | --- | --- | --- |
| 새 질문, 공감 수 변경, 질문 삭제 | - | 보냄 | 보냄 |
| AI 묶기 결과, AI 초안, 강사의 초안 수정, AI 처리 상태 | - | - | 보냄 |
| 승인, 승인 취소 | 보냄 | 보냄 | 보냄 |
| 자료 등록·갱신, 설정 변경 | - | - | 보냄 |
| 클래스 종료 | - | 보냄 | 보냄 |

발표·참여자 채널에 싣는 승인 이벤트의 내용은, 커밋 뒤에 `published_answers`와 `published_answer_sections`에서 그 답변을 다시 읽어 만듭니다. 쓰기 요청이 들고 있던 값을 그대로 보내지 않습니다.

## 주요 쓰기 흐름

모든 쓰기는 `BEGIN IMMEDIATE`로 시작하는 트랜잭션 하나로 끝납니다. 화면에 보이는 변경이면 같은 트랜잭션의 마지막에 버전을 올리고, 커밋이 끝난 뒤에 이벤트를 보냅니다.

```sql
-- 버전 올리기(아래 흐름에서 "버전 올림"이라고 적은 곳)
UPDATE classes SET version = version + 1 WHERE id = :class_id RETURNING version;
```

- **버전을 올리는 변경**: 질문 작성·삭제, 공감·공감 취소, AI 묶기·초안 반영, 초안 수정, 승인·승인 취소, 자료 등록·갱신·삭제, 설정 변경, 종료·다시 열기, `ai_status` 갱신.
- **올리지 않는 변경**: 참여자 입장, 관리 세션·QR 코드 발급, `ai_calls` 기록, `jobs` 갱신. 화면 상태에 나타나지 않는 것들입니다.
- **버전은 하나**: 채널별로 나누지 않았습니다. 관리 채널에만 나가는 변경도 같은 번호를 올리므로 참여자가 받는 번호는 건너뛸 수 있습니다. 화면은 "이미 반영한 번호 이하면 버린다"만 하므로 문제가 없습니다.

### 참여자 입장

```sql
BEGIN IMMEDIATE;
SELECT id, allow_nickname FROM classes WHERE entry_code = :entry_code AND entry_expires_at > :now;
SELECT COUNT(*) FROM participants WHERE class_id = :class_id;        -- 참여자 수 상한 확인
INSERT INTO participants (class_id, token_hash, nickname, created_at)
VALUES (:class_id, :token_hash, :nickname, :now);
COMMIT;
```

이후 참여자 요청은 `SELECT p.id, p.nickname FROM participants AS p JOIN classes AS c ON c.id = p.class_id WHERE p.token_hash = :token_hash AND c.entry_code = :entry_code AND c.entry_expires_at > :now`로 본인과 클래스를 한 번에 확인합니다.

### 질문 작성

```sql
BEGIN IMMEDIATE;
-- 참여자와 클래스 확인(위 쿼리). 없으면 404로 끝냄
SELECT COUNT(*) FROM questions WHERE participant_id = :participant_id AND created_at > :속도_제한_기준_시각;
SELECT COUNT(*) FROM questions WHERE class_id = :class_id;           -- 클래스 총 질문 수 상한
INSERT INTO questions (class_id, participant_id, body, author_name, created_at)
VALUES (:class_id, :participant_id, :body, :author_name, :now)
RETURNING id;
-- 버전 올림
COMMIT;
```

- 한도 확인과 INSERT가 같은 쓰기 트랜잭션 안에 있어, 동시에 여러 요청을 보내도 한도를 넘지 못합니다.
- `author_name`은 익명이면 NULL, 아니면 참여자의 현재 닉네임입니다. `allow_nickname`이 0인 클래스는 항상 NULL입니다.
- 커밋 뒤 참여자·관리 채널에 새 질문을 보냅니다. AI는 이 요청에서 부르지 않습니다.

### 공감과 공감 취소

```sql
BEGIN IMMEDIATE;
-- 참여자와 클래스 확인
INSERT INTO likes (class_id, question_id, participant_id, created_at)
VALUES (:class_id, :question_id, :participant_id, :now)
ON CONFLICT DO NOTHING;
-- 변경 행 수 1: 버전 올림, 새 공감 수를 읽음
-- 변경 행 수 0: 이미 공감한 질문. 버전을 올리지 않고 이벤트도 보내지 않음
SELECT COUNT(*) FROM likes WHERE question_id = :question_id;
COMMIT;
```

- **중복**: 같은 사람이 두 번 누르거나 두 탭에서 동시에 눌러도 기본 키 때문에 한 행만 생깁니다. `ON CONFLICT DO NOTHING`이라 오류 없이 0행으로 끝나고, 응답은 처음 누른 것과 같습니다.
- **다른 클래스의 질문 ID**: `ON CONFLICT`는 외래 키 오류를 삼키지 않습니다. 복합 외래 키가 실패해 `IntegrityError`가 나고, 이를 404로 돌려줍니다. 질문이 이 클래스에 있는지 미리 조회할 필요가 없습니다.
- **취소**: `DELETE FROM likes WHERE question_id = :question_id AND participant_id = :participant_id`의 변경 행 수가 1일 때만 버전을 올립니다.
- 커밋 뒤 브로드캐스터가 1~2초 동안의 공감 수 변경을 모아 보냅니다(아키텍처 문서).

### AI 묶기 결과 반영

AI 호출은 트랜잭션 밖에서 합니다. 호출 전에 읽고, 호출하고, 결과를 한 트랜잭션으로 반영합니다.

```sql
-- 1) 읽기: 아직 안 묶인 질문과 기존 묶음
SELECT id, body FROM questions WHERE class_id = :class_id AND cluster_id IS NULL ORDER BY id;
SELECT id, title FROM clusters WHERE class_id = :class_id ORDER BY id;

-- 2) AI 호출(트랜잭션 밖). 끝나면 성공·실패와 무관하게 사용량부터 기록
INSERT INTO ai_calls (class_id, purpose, model, outcome, error_code, input_tokens, output_tokens,
                      cache_read_tokens, cache_write_tokens, cost_micros, duration_ms, created_at)
VALUES (:class_id, 'cluster', :model, :outcome, :error_code, :input_tokens, :output_tokens,
        :cache_read_tokens, :cache_write_tokens, :cost_micros, :duration_ms, :now);

-- 3) 반영
BEGIN IMMEDIATE;
-- 새 묶음마다
INSERT INTO clusters (class_id, title, created_at, updated_at)
VALUES (:class_id, :title, :now, :now) RETURNING id;
-- 제목이 바뀌거나 질문이 더해진 기존 묶음마다
UPDATE clusters SET title = :title, updated_at = :now WHERE id = :cluster_id AND class_id = :class_id;
-- 질문 배정: 1)에서 읽은 질문 중 아직 안 묶인 것만
UPDATE questions SET cluster_id = :cluster_id
WHERE class_id = :class_id AND id IN (/* 질문 ID 목록 */) AND cluster_id IS NULL;
-- 질문도 답변도 없는 빈 묶음 정리
DELETE FROM clusters
WHERE class_id = :class_id
  AND NOT EXISTS (SELECT 1 FROM questions AS q WHERE q.class_id = clusters.class_id AND q.cluster_id = clusters.id)
  AND NOT EXISTS (SELECT 1 FROM answers AS a WHERE a.cluster_id = clusters.id);
-- 처리 상태
INSERT INTO ai_status (class_id, last_started_at, last_success_at, consecutive_failures)
VALUES (:class_id, :started_at, :now, 0)
ON CONFLICT (class_id) DO UPDATE SET
    last_started_at = excluded.last_started_at,
    last_success_at = excluded.last_success_at,
    last_error_code = NULL,
    consecutive_failures = 0;
-- 버전 올림
COMMIT;
```

- **AI가 돌려준 ID를 믿지 않음**: 모든 문장에 `class_id` 조건이 있고, 복합 외래 키가 한 번 더 막습니다. AI가 없는 질문 ID나 다른 클래스의 묶음 ID를 돌려주면 0행이 되거나 오류로 트랜잭션 전체가 취소됩니다.
- **재시작에 안전**: 반영 전에 프로세스가 죽으면 질문은 `cluster_id IS NULL`로 남아 다음 주기에 다시 처리됩니다. 반영 뒤에 죽으면 이미 묶였으므로 다시 보내지 않습니다. 호출 중에 들어온 새 질문도 NULL로 남아 다음 주기에 처리됩니다.
- **묶음을 옮기는 경우**: AI가 이미 묶인 질문을 다른 묶음으로 옮기게 할지는 M2-1에서 정합니다. 옮기더라도 공개된 답변은 `answers`에 복사된 문구라 영향을 받지 않습니다.
- **실패**: AI 호출이 실패하면 3)을 건너뛰고, `ai_status`의 `last_failure_at`, `last_error_code`, `consecutive_failures + 1`만 갱신한 뒤 버전을 올려 관리 화면에 알립니다.
- 커밋 뒤 관리 채널에만 보냅니다.

### AI 답변 초안 반영

```sql
BEGIN IMMEDIATE;
-- AI가 고른 섹션 ID 중 이 클래스에 실제로 있는 것. 하나도 없으면 :status를 'handed_off', :body를 ''로 바꿈
SELECT id FROM sections WHERE class_id = :class_id AND id IN (/* 섹션 ID 목록 */);

INSERT INTO answers (class_id, cluster_id, status, question_text, body, generated_at, created_at, updated_at)
VALUES (:class_id, :cluster_id, :status, :question_text, :body, :now, :now, :now)
ON CONFLICT (cluster_id) DO UPDATE SET
    status        = excluded.status,
    question_text = excluded.question_text,
    body          = excluded.body,
    generated_at  = excluded.generated_at,
    updated_at    = excluded.updated_at,
    revision      = answers.revision + 1
WHERE answers.status IN ('draft', 'handed_off') AND answers.edited_at IS NULL
RETURNING id;

DELETE FROM answer_sections
WHERE answer_id = :answer_id
  AND EXISTS (SELECT 1 FROM answers AS a
               WHERE a.id = :answer_id AND a.class_id = :class_id
                 AND a.status IN ('draft', 'handed_off') AND a.edited_at IS NULL);

INSERT INTO answer_sections (answer_id, position, section_id, material_title, heading_path)
SELECT :answer_id, :position, s.id, m.title, s.heading_path
FROM sections AS s
JOIN materials AS m ON m.id = s.material_id
WHERE s.class_id = :class_id AND s.id = :section_id
  AND EXISTS (SELECT 1 FROM answers AS a
               WHERE a.id = :answer_id AND a.class_id = :class_id
                 AND a.status IN ('draft', 'handed_off') AND a.edited_at IS NULL);

SELECT revision FROM answers WHERE id = :answer_id AND class_id = :class_id;
COMMIT;
```

이 흐름은 다음 순서로 진행하고, 2번에서 멈추는 것이 규칙입니다.

1. AI가 고른 섹션 ID 중 이 클래스에 있는 것을 확인합니다. 하나도 없으면 저장할 상태를 `handed_off`, 본문을 빈 문자열로 바꿉니다.
2. UPSERT를 실행합니다. `RETURNING`이 행을 돌려주지 않으면 그 묶음의 답변은 강사가 이미 손댔거나 승인한 것입니다. 이때는 AI 결과를 버리고, 근거 섹션 문장을 실행하지 않은 채 트랜잭션을 끝냅니다. 버전도 올리지 않고 이벤트도 보내지 않습니다.
3. 행이 돌아왔을 때만 돌려받은 `id`로 근거 행을 지우고, 근거 섹션마다 INSERT를 실행합니다.
4. 근거 변경으로 `revision`이 더 올라가므로, 마지막에 `revision`을 다시 읽어 이벤트에 싣습니다. 그다음 버전을 올리고 커밋합니다.

- **강사 우선**: AI 호출이 진행되는 동안 강사가 초안을 고치거나 승인했다면 UPSERT의 `WHERE`가 거짓이 되어 행이 돌아오지 않습니다. AI 결과가 강사의 작업을 덮어쓰지 않습니다.
- **코드가 멈추지 않아도 0행**: 근거 섹션 문장에도 UPSERT와 같은 답변 상태 조건(`EXISTS`)을 걸었습니다. 2번에서 멈추는 처리를 빠뜨린 코드가 근거 문장을 실행해도, 승인됐거나 강사가 손댄 답변이면 0행으로 끝납니다. 조건까지 빠뜨린 문장은 승인된 답변에 대해서 트리거가 거부합니다. 세 겹(흐름의 규칙, 문장의 조건, 트리거)입니다.
- **근거는 항상 `revision`과 함께 바뀜**: 근거 행이 바뀌면 트리거가 `revision`을 올립니다. 근거가 교체되기 전의 화면을 보고 누른 승인은 0행으로 끝납니다.
- 커밋 뒤 관리 채널에만 보냅니다.

### 초안 수정

```sql
BEGIN IMMEDIATE;
UPDATE answers
SET question_text = :question_text, body = :body, status = 'draft',
    edited_at = :now, updated_at = :now, revision = revision + 1
WHERE id = :answer_id AND class_id = :class_id
  AND status IN ('draft', 'handed_off') AND revision = :revision;
-- 변경 행 수 0: 현재 행을 다시 읽어 409(다른 기기에서 먼저 바뀜)로 응답
-- 버전 올림
COMMIT;
```

### 승인

```sql
BEGIN IMMEDIATE;
UPDATE answers
SET status = 'approved', approved_at = :now, updated_at = :now, revision = revision + 1
WHERE id = :answer_id AND class_id = :class_id
  AND status = 'draft' AND revision = :revision;
-- 변경 행 수 1: 버전 올림
-- 변경 행 수 0: SELECT status, revision FROM answers WHERE id = :answer_id AND class_id = :class_id
--   status = 'approved'  → 이미 승인됨. 성공으로 응답하되 버전을 올리지 않고 이벤트도 보내지 않음
--   그 밖                → 409. 화면이 본 내용과 지금 내용이 다름
COMMIT;
```

- **중복 승인 방지**: 노트북과 휴대폰이 동시에 눌러도 쓰기 트랜잭션은 한 번에 하나만 진행됩니다. 먼저 들어온 쪽이 1행을 바꾸고, 나중 쪽은 조건에 맞는 행이 없어 0행입니다. 승인 이벤트는 한 번만 나갑니다.
- **공개되는 순간**: 커밋과 동시에 이 행이 `published_answers` 뷰에, 그 근거가 `published_answer_sections` 뷰에 나타납니다. 커밋 뒤 뷰에서 다시 읽어 세 채널에 보냅니다.
- **승인 뒤에는 고정**: 이 시점부터 답변 행과 근거 행은 승인을 취소하기 전까지 바뀌지 않습니다. 공개된 화면은 강사가 승인을 누를 때 본 화면과 같습니다.
- **승인 취소**: `UPDATE answers SET status = 'draft', approved_at = NULL, edited_at = COALESCE(edited_at, :now), updated_at = :now, revision = revision + 1 WHERE id = :answer_id AND class_id = :class_id AND status = 'approved'`. 커밋 뒤 세 채널에 "이 답변을 내림"을 보냅니다.

### 관리 화면 인증

```sql
-- 관리 링크의 토큰을 세션으로 교환
BEGIN IMMEDIATE;
SELECT id, admin_token_hash FROM classes WHERE public_id = :public_id;
-- 서버에서 hmac.compare_digest로 비교. 다르면 401
INSERT INTO admin_sessions (class_id, token_hash, created_via, created_at, expires_at)
VALUES (:class_id, :session_hash, 'token', :now, :expires_at);
COMMIT;

-- 강사용 QR 만들기: 앞의 코드를 덮어씀
INSERT OR REPLACE INTO admin_handoff_codes (class_id, code_hash, created_at, expires_at)
VALUES (:class_id, :code_hash, :now, :expires_at);

-- 휴대폰이 QR의 코드를 세션으로 교환
BEGIN IMMEDIATE;
DELETE FROM admin_handoff_codes WHERE code_hash = :code_hash AND expires_at > :now RETURNING class_id;
-- 행이 없으면 401
INSERT INTO admin_sessions (class_id, token_hash, created_via, created_at, expires_at)
VALUES (:class_id, :session_hash, 'handoff', :now, :expires_at);
COMMIT;
```

### 자료 등록과 다시 불러오기

```sql
BEGIN IMMEDIATE;
SELECT COALESCE(SUM(byte_size), 0) FROM materials WHERE class_id = :class_id;   -- 클래스별 총량 상한
-- 새 자료: INSERT INTO materials (...). 같은 URL이면 UNIQUE 오류
-- 다시 불러오기에서 content_hash가 같으면: UPDATE materials SET fetched_at = :now 만 하고 끝냄
-- 내용이 바뀌었으면:
UPDATE materials
SET content = :content, content_hash = :content_hash, byte_size = :byte_size,
    fetched_at = :now, updated_at = :now
WHERE id = :material_id AND class_id = :class_id;
DELETE FROM sections WHERE class_id = :class_id AND material_id = :material_id;
INSERT INTO sections (class_id, material_id, position, level, title, heading_path, body)
VALUES (:class_id, :material_id, :position, :level, :title, :heading_path, :body);   -- 섹션마다
UPDATE classes SET materials_changed_at = :now WHERE id = :class_id;
-- 버전 올림
COMMIT;
```

URL에서 내용을 받아 오는 일은 트랜잭션 밖에서 먼저 끝냅니다. 받아 오기에 실패하면 DB를 건드리지 않고 기존 내용을 그대로 둡니다.

## 한도 계산

값은 M1-3과 M2-2에서 정하고 설정으로 둡니다. 여기서는 계산에 필요한 컬럼과 인덱스가 있는지만 확인합니다.

| 한도 | 계산 | 쓰는 인덱스 |
| --- | --- | --- |
| 질문 글자 수 | API에서 `length(body)` 검사, DB CHECK는 1,000자 | - |
| 참여자별 질문 속도 | `COUNT(*) FROM questions WHERE participant_id = ? AND created_at > ?` | `questions_by_participant` |
| 클래스별 총 질문 수 | `COUNT(*) FROM questions WHERE class_id = ?` | `UNIQUE (class_id, id)` |
| 클래스별 참여자 수 | `COUNT(*) FROM participants WHERE class_id = ?` | `UNIQUE (class_id, id)` |
| 자료 파일 크기 | 저장 전에 바이트 수 검사 | - |
| 클래스별 자료 총량 | `SUM(byte_size) FROM materials WHERE class_id = ?` | `UNIQUE (class_id, id)` |
| AI 일일 사용량 | `SUM(cost_micros) FROM ai_calls WHERE created_at >= ?` | `ai_calls_by_time` |

IP를 저장하지 않으므로 쿠키를 지우면 참여자별 한도는 우회됩니다. 그래서 클래스별 총량 상한을 함께 둡니다(아키텍처 문서의 방침 그대로).

## 삭제 경로와 보관

- **자동 삭제(M4-1)**: `DELETE FROM classes WHERE delete_after <= :now` 한 문장입니다. 참여자, 질문, 공감, 묶음, 답변, 근거, 자료, 섹션, 관리 세션, QR 코드, AI 처리 상태가 외래 키를 따라 함께 지워집니다. 테이블별로 지우는 코드를 따로 쓰지 않으므로, 테이블을 더해도 `class_id` 외래 키만 걸면 삭제 대상에서 빠지지 않습니다.
- **남는 것**: `ai_calls`(내용 없음, `class_id`만 NULL로 바뀜)와 `jobs`입니다.
- **함께 정리하는 것**: 같은 작업이 만료된 `admin_sessions`, `admin_handoff_codes`와 오래된 `ai_calls`를 지우고, 만료 시각이 지났는데 종료되지 않은 클래스를 종료 처리합니다.
- **지운 내용이 파일에 남지 않게**: SQLite는 행을 지워도 그 자리를 덮어쓰지 않아, 지운 질문이 DB 파일 안에 한동안 남습니다. 연결을 여는 함수에서 `PRAGMA secure_delete = ON`을 켜 지운 자리를 0으로 덮어씁니다. 백업 파일도 보관 기간보다 오래 두지 않습니다(M0-6, M4-1). 맥미니의 Time Machine 같은 전체 백업은 지운 질문을 오래 들고 있게 되므로 DB 볼륨을 대상에서 뺍니다.
- **삭제와 SSE**: 클래스를 지울 때 그 클래스의 SSE 채널을 닫습니다. 클래스 ID는 다시 쓰이지 않으므로(AUTOINCREMENT) 남은 연결이 다른 클래스의 이벤트를 받는 일은 없습니다.
- **강사가 직접 지우기**: 클래스 삭제도 같은 문장입니다. 질문 하나를 지우는 것도 `DELETE FROM questions WHERE id = ? AND class_id = ?`로 가능하고 공감이 함께 지워집니다.

## 가정한 값

기획서의 미결 사항과, 뒤 작업에서 확정할 값에 대해 아래와 같이 가정하고 설계했습니다. 모두 설정값이거나 행에 저장되는 값이라, 바꿔도 스키마는 그대로입니다.

| 항목 | 가정 | 확정할 작업 | 스키마에 미치는 영향 |
| --- | --- | --- | --- |
| 보관 기간(기획서 미결) | 종료 후 30일 뒤 클래스 전체 삭제 | M4-1 | 없음. `delete_after`에 계산해 저장 |
| 한 클래스 최대 참여 인원(기획서 미결) | 동시 접속 100명 기준. 참여자 행은 클래스당 300개까지 | M1-3, M1-9 | 없음 |
| 클래스별 총 질문 수 | 500개 | M1-3 | 없음 |
| 질문 길이 | API 300자 | M1-3 | DB CHECK 1,000자 이내면 없음 |
| 참여자별 질문 속도 | 1분에 3개 | M1-3 | 없음 |
| 닉네임 길이 | 20자 | M1-3 | CHECK에 반영됨 |
| 입장 링크 기본 만료 | 시작 예정 시각이 있으면 그 24시간 뒤, 없으면 생성 7일 뒤. 강사가 바꿀 수 있음 | M1-1 | 없음 |
| 종료 뒤 참여자 화면 | 열리지 않음(읽기 포함) | M1-3 | 없음 |
| 관리 세션 수명 | 30일 | M1-1 | 없음 |
| 강사용 QR 코드 수명 | 3분 | M1-7 | 없음 |
| 자료 크기 | 파일당 200KB, 클래스당 합계 1MB | M2-2 | 없음 |
| 답변 길이 | 대표 질문 300자, 본문 4,000자 | M3-2 | CHECK에 반영됨 |
| 보여 줄 묶음 개수 | 기본 3, 1~20 | M2-6 | CHECK에 반영됨 |
| AI 호출 기록 보관 | 180일 | M4-1 | 없음 |

## 택하지 않은 대안

| 대안 | 택하지 않은 이유 |
| --- | --- |
| 시각을 정수(유닉스 밀리초)로 저장 | 계산은 쉽지만 DB를 직접 열어 볼 때 읽을 수 없음. 아키텍처 문서가 ISO 8601로 정했고, 고정 형식과 CHECK로 비교 문제를 없앴음 |
| 무작위 문자열을 기본 키로 사용 | 모든 외래 키와 인덱스가 커짐. 정수 키에 코드 컬럼을 따로 두면 코드를 다시 발급해도 다른 테이블을 고치지 않음 |
| 묶음과 답변을 한 테이블로 | AI가 계속 고치는 행과 공개되는 행이 같아짐. AI의 제목 수정이 승인 없이 공개 화면에 반영될 수 있음 |
| 묶음에도 승인 상태 컬럼 | 묶음만 따로 공개되는 화면이 없음. 대표 질문은 답변 행에 복사되어 함께 승인되므로 상태가 한곳에 있어야 조건도 하나로 끝남 |
| 승인(`approved`)과 공개(`published`)를 다른 상태로 | 기획서의 흐름은 "승인하면 나간다"임. 상태를 둘로 나누면 "승인됐지만 비공개"를 걸러야 하는 조건이 늘고, 어느 쪽이 공개 조건인지 헷갈릴 여지가 생김. 미리 준비해 두려는 경우는 초안을 고쳐 두고 질의응답 때 승인하면 됨 |
| 질문과 묶음을 연결 테이블(다대다)로 | 묶기는 중복 제거라 질문이 한 묶음에만 속함. 컬럼 하나가 "아직 안 묶임"까지 표현함 |
| 공감 수를 `questions`에 저장(또는 트리거로 유지) | 숫자와 행이 어긋날 수 있고 공감마다 질문 행을 고쳐야 함. 이 규모에서는 조회 때 세는 비용이 작음 |
| 답변 수정 이력 테이블 | MVP 화면에 이력을 보여 주는 곳이 없음. 동시 수정 방지는 `revision` 숫자로 충분 |
| 근거 섹션을 JSON 컬럼으로 | 섹션이 지워질 때 연결을 끊는 일을 외래 키에 맡길 수 없고, 공개 뷰에서 조건을 걸기 어려움 |
| 자료를 다시 불러올 때 섹션 버전을 보관 | 승인된 답변에 필요한 것은 근거의 이름뿐이라 복사로 충분. 버전 관리는 테이블과 조회를 모두 복잡하게 만듦 |
| 관리자 토큰을 쿠키에 그대로 두기 | 강사용 QR로 들어온 휴대폰에는 줄 토큰 원문이 서버에 없음. 기기별로 끊을 수도 없음 |
| 서명만 한 쿠키(세션 저장 없음) | 저장은 없지만 특정 기기만 끊을 수 없고, 서명 키 관리가 더해짐. 세션 행은 클래스당 몇 개뿐 |
| SSE 이벤트를 테이블에 쌓기 | 아키텍처 문서가 "재연결 때 지나간 이벤트를 재생하지 않고 현재 상태를 새로 받는다"로 정함. 버전 번호 하나면 됨 |
| 채널별 버전 번호 | 화면은 번호의 대소만 비교하므로 하나로 충분. 올리는 문장이 하나면 빠뜨릴 일도 줄어듦 |
| 일별 AI 사용량 합계 테이블 | 호출별 행이 있으면 합계는 계산으로 나오고, 실패율·모델별 비용도 볼 수 있음. 행 수는 강의당 수백 개 수준 |
| 삭제 표시 컬럼(`deleted_at`)으로 지우기 | "보관 기간 뒤 자동 삭제"는 실제로 지워야 함. 모든 조회에 조건을 더하는 부담도 생김 |
| IP로 속도 제한 | "IP 등 식별 정보를 남기지 않음" 원칙에 어긋남 |
| 접속 인원·참여자 마지막 접속 시각 기록 | 읽기 요청마다 쓰기가 생김. 접속 인원은 SSE 구독자 수로 충분 |

## 넣지 않은 것과 나중에 넣는 방법

MVP 범위 밖이거나 뒤 작업에서 필요성이 정해지는 것들입니다. 모두 NULL을 허용하는 컬럼 추가(`ALTER TABLE ... ADD COLUMN`)나 새 테이블로 넣을 수 있어 지금 자리를 잡아 두지 않았습니다.

| 필요해질 수 있는 것 | 넣는 방법 | 정해질 작업 |
| --- | --- | --- |
| 부적절한 질문 숨기기 | `questions.hidden_at` 추가, `question_feed`에 조건 추가. 그 전에는 강사가 질문을 삭제 | 이후 단계 |
| 참여자의 질문 수정 | `questions_content_is_frozen` 트리거를 "작성자 본인의 수정"만 통과하도록 고침(트리거는 테이블을 새로 만들지 않고 바꿀 수 있음) | 이후 단계 |
| "현장에서 답함" 표시 | `clusters.resolved_at` 추가 | M3-4, M4-4 |
| 발표 화면에 지금 띄울 답변 지정 | `classes.presenting_answer_id` 추가 | M3-5 |
| AI 인용 구절 보관 | `answer_sections.quote` 추가 | M3-2 |
| 클래스별 AI 끄기 | `classes.ai_enabled` 추가 | M2-1 |
| AI 원본 초안 보관(강사 수정량 측정) | `answers.ai_body` 추가 | M4-4 |
| 섹션 전문 검색 | `sections`를 가리키는 FTS5 가상 테이블(trigram 토크나이저) 추가 | M3-1 |
| 질문과 공개 답변의 연결을 참여자에게 표시 | 승인 시점의 질문 목록을 복사해 두는 테이블 추가 | 이후 단계 |

상태값을 더하거나 CHECK를 바꾸는 변경은 SQLite에서 테이블을 새로 만들어 옮기는 마이그레이션이 필요합니다. `answers.status`의 값 목록과 코드 길이는 그런 변경에 해당하므로 바꾸기 전에 이 문서부터 고칩니다.

## 뒤 작업에 넘기는 것

로드맵 M1~M4의 각 작업이 필요로 하는 데이터가 모델에 있는지 대조한 결과와, 각 작업에 넘기는 결정입니다.

### M0

| 작업 | 이 문서에서 넘기는 내용 |
| --- | --- |
| M0-3 서버 골격 | "테이블 정의"의 `CREATE` 문을 순서대로 `0001_init.sql`에 넣음. 시작할 때 SQLite가 3.37 이상인지 확인(`STRICT`). 연결 함수에서 `foreign_keys = ON`, `busy_timeout`, `synchronous = NORMAL`, `secure_delete = ON` 설정. 연결은 자동 커밋 모드로 열고 `BEGIN IMMEDIATE`와 `COMMIT`을 직접 실행. 프로세스가 떠 있는 동안 연결 하나를 열어 둠(아키텍처 문서). 마이그레이션 파일 하나를 트랜잭션 하나로 적용하고 `user_version`을 같은 트랜잭션에서 올림. 공용 함수: `utc_now()`, 코드 생성, 토큰 해시 |
| M0-4 보안 기본선 | 예시·테스트 데이터의 코드와 토큰은 테스트 안에서 만들어 쓰고 저장소에 실제 값을 두지 않음 |
| M0-6 맥미니 운영 준비 | DB 백업을 보관 기간보다 오래 두지 않음. Time Machine 같은 전체 백업에서 DB 볼륨을 뺌 |

### M1 질문 수집

| 작업 | 쓰는 테이블·컬럼 | 넘기는 결정 |
| --- | --- | --- |
| M1-1 클래스·토큰·입장 링크 | `classes`(코드 3종, `admin_token_hash`, `entry_expires_at`, `closed_at`, `delete_after`), `admin_sessions` | 코드 형식과 길이, 토큰은 SHA-256 해시로 저장, 쿠키에는 세션 값. 쿠키는 클래스별로 구분(경로에 클래스 ID 포함). 입장 링크 기본 만료와 세션 수명 확정. 토큰 재발급은 해시 교체 + 세션·QR 코드 삭제 |
| M1-2 QR·입장 링크 | `classes.entry_code` | QR은 주소에서 그때그때 만들고 저장하지 않음 |
| M1-3 입장·질문·공감 | `participants`, `questions`, `likes` | 입장·질문·공감 트랜잭션. 한도 값 확정(가정값 표). 참여자 쿠키는 클래스별로 구분(경로에 입장 코드 포함). 공감은 INSERT 한 번, 외래 키 오류는 404. `participant_id`는 응답에 넣지 않음. 없는 코드 조회의 속도 제한은 메모리에서 |
| M1-4 SSE | `classes.version` | 버전은 쓰기 트랜잭션 안에서 올리고 커밋 뒤에 전송. 버전을 올리는 변경 목록. 접속 인원은 DB에 없음 |
| M1-5 참여자 화면 | `question_feed`, 본인 `likes`·`questions` | 모두에게 같은 부분과 사람마다 다른 부분(ID 목록)을 나눠 받음 |
| M1-6 관리 화면 | 현황 쿼리, `question_feed` | 공감순 정렬은 `like_count`로. 질문 수·참여자 수는 인덱스로 셈 |
| M1-7 강사 휴대폰 | `admin_handoff_codes`, `admin_sessions.created_via` | 클래스당 유효 코드 하나, `DELETE ... RETURNING`으로 1회 사용. 코드 수명 확정 |
| M1-8 개인정보 점검 | 전체 스키마 | IP·User-Agent 컬럼 없음, 쿠키 값은 해시만, 익명 질문은 `author_name`이 NULL이고 닉네임과 조인하지 않음. 점검 대상은 로그와 `error_code`에 내용이 섞이는지 |
| M1-9 부하 테스트 | 인덱스 전체 | 공감 한 번이 "INSERT + 버전 UPDATE + COUNT" 한 트랜잭션. 참여자용 상태는 버전마다 한 번만 만듦 |

### M2 AI 정리

| 작업 | 쓰는 테이블·컬럼 | 넘기는 결정 |
| --- | --- | --- |
| M2-1 AI 파이프라인 | `questions.cluster_id`, `clusters`, `ai_status`, `jobs`, `ai_calls`, `classes.materials_changed_at` | 할 일은 데이터에서 읽음("AI 처리 대기 판단"). AI는 처리한 질문을 반드시 묶음에 넣음. 이미 묶인 질문을 옮길지, 초안을 어느 묶음까지 만들지, 다시 만들지 결정. 묶기 결과의 구조화 출력은 "기존 묶음 ID 또는 새 묶음, 제목, 질문 ID 목록" 형태면 반영 트랜잭션에 그대로 들어감 |
| M2-2 자료 등록 | `materials` | `content_hash`로 변경 여부 판단, 같은 URL 중복은 UNIQUE 오류. 크기 한도 확정. 가져오기는 트랜잭션 밖에서 |
| M2-3 섹션 분할 | `sections` | `position`, `level`, `title`, `heading_path`, `body`의 뜻. 내용이 바뀌면 섹션 전체 교체 |
| M2-4 AI 클라이언트 | `ai_calls` | 호출마다 한 행, 성공·실패 모두 기록. `error_code`는 짧은 코드만. 일일 상한의 단위와 하루의 경계 확정 |
| M2-5 묶기 프롬프트 | `clusters.title`(300자), `questions.body` | AI가 돌려준 ID는 `class_id` 조건으로 검증됨. AI의 요약은 `clusters.title`에만 쓰고 질문 원문은 고칠 수 없음(트리거) |
| M2-6 우선순위·상위 N | `classes.top_n`, 묶음 목록 쿼리, `ai_status` | 우선순위는 저장하지 않고 조회 때 계산. 가중치 확정 |
| M2-7 평가 세트 | 없음(파일로 관리) | 예시 질문은 `questions.body` 길이 한도 안에서 |
| M2-8 안내 문구 | 없음 | - |

### M3 답변 초안

| 작업 | 쓰는 테이블·컬럼 | 넘기는 결정 |
| --- | --- | --- |
| M3-1 근거 섹션 검색 | `sections`(`title`, `heading_path`, `body`) | 클래스의 섹션은 UNIQUE 인덱스 순서로 읽음. 전문 검색이 필요하면 FTS5 추가 |
| M3-2 답변 초안 | `answers`, `answer_sections` | AI 초안은 유효한 근거가 있어야 `draft`, 없으면 `handed_off`. UPSERT가 행을 돌려주지 않으면 근거 문장을 실행하지 않고 끝냄. 근거 문장에는 답변 상태 조건을 걸고, 근거는 `INSERT ... SELECT`로 이름을 복사. 인용 구절을 쓰기로 하면 컬럼 추가 |
| M3-3 승인 흐름 | `answers.status`, `revision`, 트리거 7개, 뷰 | 전이 표와 UPDATE 조건. 승인·수정 요청은 `revision`을 함께 받음. 0행일 때 "이미 승인됨"과 "내용이 바뀜"을 구분. 공개 모듈 SQL의 이름 검사 테스트. 시험할 트리거: `answers_no_insert_approved`, `answers_approve_only_from_draft`, `answers_approved_is_frozen`, `answer_sections_guard_insert`, `answer_sections_guard_update`, `answer_sections_guard_delete`, `questions_content_is_frozen`. 함께 시험할 경우: 승인된 답변의 근거를 직접 바꾸면 거부, 자료 다시 불러오기와 클래스 삭제는 승인된 답변이 있어도 통과, 승인 취소 뒤 근거 교체 가능, 근거가 바뀌면 `revision`이 달라져 예전 화면의 승인이 0행 |
| M3-4 관리 화면 | 현황 쿼리(승인 대기 수, 넘김 수), 묶음 목록 쿼리 | 화면은 답변의 `revision`을 들고 있다가 요청에 실음. `revision`은 같은지만 비교하고 크기나 간격에 의미를 두지 않음. 409를 받으면 새 내용을 보여 줌 |
| M3-5 발표 화면 | `classes.show_code`, `published_answers`, `published_answer_sections` | 발표용 모듈은 이 셋만 읽음. 지금 띄울 답변을 서버에서 지정하려면 컬럼 추가 |
| M3-6 참여자 화면 | `published_answers`, `published_answer_sections` | 질문과 답변의 연결은 보여 주지 않음 |
| M3-7 보안 검토 | 전체 | 검토할 경계: 뷰가 내보내는 컬럼과 "공개 뷰의 컬럼별 고정 수단" 표, 화면별 조회 범위 표, 트리거 7개, 승인 UPDATE가 관리 API 한 곳에만 있는지, 모든 ID 조회의 `class_id` 조건, 해시 저장, 만료 조건(`entry_expires_at`, 세션, QR 코드) |

### M4 실전 테스트

| 작업 | 쓰는 테이블·컬럼 | 넘기는 결정 |
| --- | --- | --- |
| M4-1 보관·자동 삭제 | `classes.delete_after`, 연쇄 삭제, `jobs` | 삭제는 `DELETE FROM classes` 한 문장. 같은 작업에서 만료된 세션·QR 코드·오래된 `ai_calls` 정리와 종료 안 된 클래스의 종료 처리. 삭제할 때 SSE 채널 닫기. 보관 기간 확정 |
| M4-2 점검 목록 | `materials.fetched_at`, `ai_calls` | 자료를 다시 불러온 시각과 오늘의 AI 사용량을 관리 화면에서 확인 |
| M4-3 운영 모니터링 | `ai_calls`, `jobs`, `ai_status` | AI 사용량·실패율은 `ai_calls`, 작업 생존은 `jobs`에서 읽음 |
| M4-4 실전 적용 후 개선 | - | "넣지 않은 것" 표의 항목을 피드백에 따라 추가 |
