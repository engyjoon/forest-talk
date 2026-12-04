"""시각: DB에 넣는 시각은 모두 이 모듈에서 만든다.

형식은 `2026-12-04T01:23:45.678Z` 한 가지(UTC, 밀리초 3자리, 끝은 Z)다.
길이와 자리가 고정이라 문자열 비교가 곧 시간 비교가 된다(docs/data-model.md "시각").
"""

from datetime import UTC, datetime

# 시각 컬럼의 CHECK와 같은 모양. 테스트와 입력 검사에서 쓴다.
UTC_TEXT_GLOB = "????-??-??T??:??:??.???Z"


def format_utc(moment: datetime) -> str:
    """시간대가 있는 datetime을 DB 시각 형식으로 바꾼다."""
    if moment.tzinfo is None:
        raise ValueError("시간대가 없는 datetime은 받지 않습니다.")
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def utc_now() -> str:
    """지금 시각을 DB 시각 형식으로 돌려준다."""
    return format_utc(datetime.now(UTC))
