# Forest Talk (포레스트 톡)

AI-assisted lecture Q&A — QR 입장, 익명 질문, AI 질문 요약과 강의 자료 기반 답변 초안

강의 참여자는 QR 코드나 공유된 링크로 들어와 부담 없이 익명으로 질문하고, AI는 강의 중에 질문을 묶고 요약해 강의 자료(Markdown)를 근거로 답변 초안을 준비합니다. 강사는 강의용 노트북(또는 휴대폰)에서 정리된 질문과 초안을 확인하고, 승인한 답변만 화면에 띄웁니다.

> 개인 강의에서 직접 쓰기 위한 비상업 프로젝트입니다.

## 주요 기능 (MVP)

- 클래스 생성과 QR 코드·공유용 입장 링크 발급
- 앱 설치 없이 QR이나 링크로 웹 입장, 익명 질문과 공감
- 강의용 노트북에서 전체 현황 확인, 휴대폰에서도 확인·승인
- 강의 자료(MD 파일 또는 GitHub URL) 등록
- AI의 질문 묶기·요약·우선순위 정리
- 강의 자료 근거 답변 초안, 강사 수정·승인 후 참여자 화면과 발표 화면에 공개

## 문서

- [기획서](docs/planning.md)
- [개발 로드맵](docs/roadmap.md)
- [아키텍처](docs/architecture.md)
- [데이터 모델](docs/data-model.md)

## 상태

M0 준비 단계입니다. 기술 스택은 FastAPI + SQLite + SSE, 화면은 Preact + htm(빌드 없음), 웹서버는 Caddy로 정했습니다([아키텍처](docs/architecture.md)). 서버 골격(설정, DB와 마이그레이션, 헬스 체크, 테스트)까지 만들었고, 기능 API와 화면은 아직 없습니다.

## 로컬 실행

[uv](https://docs.astral.sh/uv/)가 필요합니다. Python 3.13은 uv가 받아 옵니다. 명령은 모두 `server/` 폴더에서 실행합니다.

```bash
cd server
uv sync
cp .env.example .env   # OWNER_SECRET에 32자 이상 무작위 값을 넣습니다
uv run python -m app   # http://127.0.0.1:8000/api/health
```

- `OWNER_SECRET`이 비어 있으면 서버가 시작하지 않습니다. 값은 `python -c "import secrets; print(secrets.token_urlsafe(32))"`로 만듭니다.
- DB 파일은 기본으로 `server/data/forest-talk.db`에 생기고, 시작할 때 마이그레이션이 적용됩니다.

## 테스트

```bash
cd server
uv run pytest
uv run ruff check
uv run ruff format --check
```
