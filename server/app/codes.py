"""주소용 코드와 비밀값(docs/data-model.md "식별자와 비밀값 형식").

- 주소용 코드(클래스 ID, 입장 코드, 발표 코드)는 서로 따로 뽑은 소문자 base32 무작위 값이다.
- 비밀값(관리자 토큰, 관리 세션 값, 강사용 QR 코드, 참여자 쿠키 값)은 256비트 무작위 값이고
  DB에는 SHA-256 해시(16진수 64자)만 저장한다.
"""

import hashlib
import secrets

# Crockford base32의 소문자. 헷갈리는 i, l, o, u를 뺐다.
# 테이블 CHECK의 `NOT GLOB '*[^0-9a-hjkmnp-tv-z]*'`와 같은 글자 집합이다.
CODE_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"

CLASS_PUBLIC_ID_LENGTH = 16  # 80비트
ENTRY_CODE_LENGTH = 10  # 50비트
SHOW_CODE_LENGTH = 12  # 60비트

TOKEN_BYTES = 32  # 256비트, token_urlsafe로 43자


def _random_code(length: int) -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(length))


def new_class_public_id() -> str:
    """관리 주소 `/admin/<클래스ID>`의 클래스 ID."""
    return _random_code(CLASS_PUBLIC_ID_LENGTH)


def new_entry_code() -> str:
    """참여자 주소 `/j/<입장코드>`와 QR의 입장 코드."""
    return _random_code(ENTRY_CODE_LENGTH)


def new_show_code() -> str:
    """발표 화면 주소 `/show/<발표코드>`의 발표 코드."""
    return _random_code(SHOW_CODE_LENGTH)


def normalize_code(code: str) -> str:
    """주소로 받은 코드를 조회 전에 소문자로 바꾼다."""
    return code.strip().lower()


def new_token() -> str:
    """관리자 토큰, 관리 세션 값, 강사용 QR 코드, 참여자 쿠키 값에 쓰는 비밀값."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """비밀값의 SHA-256 해시(16진수 64자). DB에는 이 값만 저장한다."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
