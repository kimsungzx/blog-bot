# AI 블로그 자동 수익화 시스템 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** GitHub Actions에서 하루 2회 실행되어 고수익 주제를 고르고, Gemini 무료 API로 글을 쓰고, 자동 품질 점검 후 구글 블로거에 발행하는 Python 봇.

**Architecture:** `src/blogbot/` 패키지가 단계별 모듈(주제 → 작성 → 점검 → 발행 → 기록)로 나뉘고, `main.py`가 이를 순서대로 호출한다. 외부 의존(Gemini, Blogger, 자동완성)은 각각 얇은 클래스/함수 뒤에 두어 테스트에서 가짜로 바꾼다. 상태는 `data/history.json` 하나에 두고 워크플로가 매 실행 후 커밋한다.

**Tech Stack:** Python 3.12, `google-genai`, `requests`, `pyyaml`, `pytest`, GitHub Actions, Blogger API v3 (REST).

**Spec:** `docs/superpowers/specs/2026-11-29-ai-blog-automation-design.md`

## Global Constraints

- 운영 비용 0원: 유료 API·유료 모델 사용 금지. Gemini 모델명은 환경변수 `GEMINI_MODEL`(기본값은 구현 시점 공식 문서상 무료 등급 Flash 모델, 예: `gemini-2.5-flash`).
- 비밀값은 환경변수로만 읽는다: `GEMINI_API_KEY`, `BLOGGER_CLIENT_ID`, `BLOGGER_CLIENT_SECRET`, `BLOGGER_REFRESH_TOKEN`, `BLOGGER_BLOG_ID`. 로그·예외 메시지에 출력 금지.
- 글 분량: HTML 태그 제거 후 공백 포함 **2,000~3,500자** (면책 문구·참고 자료 제외).
- 글 구조: `<h2>` 4~6개, `<table>` 또는 `<ul>/<ol>` 1개 이상, FAQ 3개, 요약.
- 구체 수치(금액·날짜·자격요건)는 그라운딩 출처가 있을 때만. 출처 링크와 "YYYY년 M월 기준, 최종 내용은 공식 사이트에서 확인" 문구 동반. 출처가 1년보다 오래돼 보이면 사용 금지.
- 그라운딩 불가 시 수치를 쓰지 않는 모드로 자동 전환.
- 모든 글 하단에 고정 면책 문구(코드가 붙임, LLM이 아님).
- 금지: 특정 대출·투자 상품 추천, 의료 진단, 수익 보장 표현.
- 발행: 하루 2회, 한국 시간 08:00 / 19:00 (UTC cron `0 23 * * *`, `0 10 * * *`), 회차당 1편.
- 품질 미달 시 피드백 넣어 1회 재작성, 또 미달이면 그 회차 발행 안 함(다음 후보로 넘어가지 않음).
- API 오류: 지수 백오프 최대 3회 재시도. 3회 연속 회차 실패 시 프로세스 종료코드 1.
- 매 실행 `history.json`의 `last_run` 갱신 후 커밋(60일 비활성 중지 방지).
- 실행 시작 시 블로거 최근 글 20개 제목을 읽어 기록에 병합(커밋 실패 복구).
- JSON 파일은 `ensure_ascii=False`, UTF-8.
- 사용자 안내 문서는 한국어.

## Review Focus

1. Gemini 무료 한도 초과(429) → 재시도 후 회차를 조용히 건너뛰고 실패 카운트 증가, 비밀값이 섞인 트레이스백 없이 종료. (Task 3 테스트)
2. 그라운딩 출처 없이 숫자(원, %, 날짜)가 들어간 글 → 품질 점검 실패. (Task 5 테스트)
3. Gemini 응답이 ```json 코드펜스로 감싸지거나 앞뒤에 잡문이 붙음 → 정상 파싱, 파싱 불가면 해당 시도 실패로 처리. (Task 3 테스트)
4. `history.json`이 없거나 깨짐 → 깨진 파일은 `history.json.bak`로 보존하고 빈 기록으로 시작, 블로거 최근 글로 복구. (Task 2 테스트)
5. 구글 자동완성이 차단/비JSON 응답 → 시드 키워드만으로 후보 생성. (Task 4 테스트)

---

### Task 1: 개발 환경과 프로젝트 골격

**Files:**
- Create: `pyproject.toml`, `requirements.txt`, `.gitignore`, `src/blogbot/__init__.py`, `tests/__init__.py`, `tests/test_smoke.py`

**Interfaces:**
- Produces: 패키지 `blogbot` import 가능, `pytest` 실행 가능.

- [ ] **Step 1: Python 3.12 설치** — `winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements`. 확인: 새 셸에서 `py -3.12 --version` → `Python 3.12.x`.
- [ ] **Step 2: git 초기화와 가상환경** — `git init`, `py -3.12 -m venv .venv`. `.gitignore`: `.venv/`, `__pycache__/`, `.env`, `*.pyc`, `.pytest_cache/`.
- [ ] **Step 3: 의존성 파일** — `requirements.txt`: `google-genai`, `requests`, `pyyaml`, `pytest` (설치 후 실제 버전으로 `==` 고정). `pyproject.toml`: src 레이아웃, `[tool.pytest.ini_options] pythonpath = ["src"]`.
- [ ] **Step 4: 스모크 테스트 작성** — `test_import`: `import blogbot` 성공.
- [ ] **Step 5: 실행** — `.venv/Scripts/python -m pip install -r requirements.txt && .venv/Scripts/python -m pytest -q` → `1 passed`.
- [ ] **Step 6: 커밋** — `chore: 프로젝트 골격`. (spec 문서와 이 계획도 함께 커밋)

### Task 2: 기록 관리 (history)

**Files:**
- Create: `src/blogbot/history.py`, `data/history.json`(초기값), `tests/test_history.py`

**Interfaces:**
- Produces:
  - `@dataclass History: posts: list[dict]` (각 dict: `title`, `topic`, `url`, `published_at` ISO), `consecutive_failures: int`, `last_run: str | None`
  - `load_history(path: Path) -> History`
  - `save_history(path: Path, h: History) -> None`
  - `is_duplicate(topic: str, h: History, threshold: float = 0.6) -> bool` — 공백·기호 제거 후 `difflib.SequenceMatcher` 비율이 threshold 이상인 기존 `topic` 또는 `title`이 있으면 True
  - `merge_remote_titles(h: History, titles: list[str]) -> None` — 기록에 없는 제목을 `{"title": t, "topic": t, "url": "", "published_at": ""}`로 추가

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_load_missing_returns_empty`: 없는 경로 → `posts == []`, `consecutive_failures == 0`
  - `test_load_corrupt_backs_up`: `"{broken"` 파일 → 빈 History 반환, `history.json.bak` 존재
  - `test_roundtrip_korean`: 한글 제목 저장 후 파일 원문에 `"청년"`이 그대로 보임(이스케이프 아님), 다시 읽으면 동일
  - `test_is_duplicate`: 기존 `"청년도약계좌 신청 방법"` → `"청년도약계좌 신청방법"` True, `"근로장려금 신청 자격"` False
  - `test_merge_remote_titles`: 기존 1개 + 원격 2개(1개 중복) → 총 2개
- [ ] **Step 2: 실행해 실패 확인** — `pytest tests/test_history.py -v` → ImportError
- [ ] **Step 3: 구현** — `data/history.json` 초기값 `{"posts": [], "consecutive_failures": 0, "last_run": null}`
- [ ] **Step 4: 통과 확인** — `pytest tests/test_history.py -v` → 5 passed
- [ ] **Step 5: 커밋** — `feat: 발행 기록 관리`

### Task 3: Gemini 래퍼

**Files:**
- Create: `src/blogbot/llm.py`, `tests/test_llm.py`

**Interfaces:**
- Produces:
  - `@dataclass Source: title: str, uri: str`
  - `@dataclass LLMResult: text: str, sources: list[Source], grounded: bool`
  - `class LLMError(Exception)` — 메시지에 API 키 포함 금지
  - `class GeminiClient: __init__(api_key: str, model: str, sleep=time.sleep)`; `generate(prompt: str, grounding: bool = False) -> LLMResult`
  - `parse_json_response(text: str) -> dict` — 코드펜스 제거 후 첫 `{`부터 마지막 `}`까지 `json.loads`, 실패 시 `LLMError`

- [ ] **Step 1: 실패하는 테스트 작성** (내부 SDK 호출은 `GeminiClient._call(prompt, grounding)`로 분리해 monkeypatch)
  - `test_parse_json_plain` / `test_parse_json_fenced`(```` ```json\n{"a":1}\n``` ```` → `{"a":1}`) / `test_parse_json_with_chatter`("다음은 결과입니다:\n{...}\n끝") / `test_parse_json_invalid_raises`
  - `test_retry_then_success`: `_call`이 429 예외 2번 후 성공 → 결과 반환, sleep 2번 호출(1s, 2s)
  - `test_retry_exhausted_raises_llmerror`: 429 4번 → `LLMError`, 메시지에 api_key 문자열 없음
  - `test_grounding_unavailable_falls_back`: grounding=True에서 `_call`이 "tool not supported" 류 400 예외 → grounding=False로 재호출, `grounded is False`
- [ ] **Step 2: 실패 확인** — `pytest tests/test_llm.py -v`
- [ ] **Step 3: 구현** — `google.genai.Client(api_key=...)`. 그라운딩은 `types.Tool(google_search=types.GoogleSearch())`. 출처는 `candidates[0].grounding_metadata.grounding_chunks[*].web.{title,uri}`(없으면 빈 리스트, `grounded = len(sources) > 0`). 그라운딩 도구와 JSON 응답 스키마는 함께 못 쓸 수 있으므로 JSON은 프롬프트로 요청하고 `parse_json_response`로 파싱. 재시도 대상: 429·500·503. 백오프 1s, 2s, 4s.
- [ ] **Step 4: 통과 확인** — 7 passed
- [ ] **Step 5: 커밋** — `feat: Gemini 래퍼`

### Task 4: 주제 선정

**Files:**
- Create: `src/blogbot/topics.py`, `data/seeds.yaml`, `tests/test_topics.py`

**Interfaces:**
- Consumes: `History`, `is_duplicate` (Task 2), `GeminiClient`, `parse_json_response` (Task 3)
- Produces:
  - `load_seeds(path: Path, month: int) -> list[tuple[str, float]]` — (키워드, 가중치)
  - `expand_autocomplete(keyword: str, get=requests.get) -> list[str]` — `https://suggestqueries.google.com/complete/search?client=firefox&hl=ko&q=<kw>`, 응답 `[q, [제안...]]`. 오류·비JSON·타임아웃(5s) 시 `[]`
  - `build_candidates(seeds, h: History, sample: int = 8, rng=random) -> list[str]` — 가중치 기반 시드 8개 추출 → 시드+자동완성 결과 → 중복 제거
  - `pick_topic(candidates: list[str], llm: GeminiClient) -> str` — 프롬프트로 `{"topic": "..."}` 요청. 응답 topic이 후보에 없으면 첫 후보 반환

`data/seeds.yaml` 형식:
```yaml
categories:
  - name: 정부지원금
    weight: 3
    keywords: [청년도약계좌, 부모급여, 근로장려금, ...]
  - name: 생활금융
    weight: 2
    keywords: [...]
  - name: 세금
    weight: 1
    keywords: [...]
    boost_months: {1: 3, 2: 3, 5: 3}   # 해당 월 가중치 배수
```
카테고리별 키워드 30개 내외는 구현자가 작성. 금지 주제(특정 상품 추천, 의료, 투자 수익) 넣지 않음.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `test_load_seeds_boost`: month=1 → 세금 키워드 가중치 3, month=6 → 1
  - `test_autocomplete_parses`: 가짜 get이 `["청년", ["청년도약계좌", "청년월세지원"]]` → 두 개 반환
  - `test_autocomplete_blocked_returns_empty`: 가짜 get이 HTML/429/예외 → `[]`
  - `test_build_candidates_excludes_duplicates`: 기록에 `"부모급여 신청 방법"` → 후보에 `"부모급여 신청방법"` 없음
  - `test_pick_topic_falls_back_to_first`: 가짜 llm이 후보에 없는 topic 반환 → 후보[0]
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 5 passed
- [ ] **Step 5: 커밋** — `feat: 고수익 주제 선정`

### Task 5: 글 작성과 품질 점검

**Files:**
- Create: `src/blogbot/writer.py`, `src/blogbot/quality.py`, `src/blogbot/prompts.py`, `tests/test_writer.py`, `tests/test_quality.py`

**Interfaces:**
- Consumes: `GeminiClient`, `LLMResult`, `Source`, `parse_json_response` (Task 3), `History`, `is_duplicate` (Task 2)
- Produces:
  - `@dataclass Article: title: str, html: str, labels: list[str], sources: list[Source], grounded: bool, topic: str`
  - `write_article(topic: str, llm: GeminiClient, today: date, feedback: list[str] | None = None) -> Article` — grounding=True로 호출, `{"title","labels","html"}` 파싱. `grounded`가 False면 "구체 수치 금지" 프롬프트로 생성. 코드가 html 끝에 "참고 자료" 목록(sources 있을 때)과 `DISCLAIMER`를 붙임
  - `DISCLAIMER: str` (writer.py 상수) — `"<p><small>이 글은 정보 제공 목적으로 작성되었으며, 제도 내용은 변경될 수 있습니다. 신청 전 반드시 해당 기관 공식 사이트에서 최신 내용을 확인하세요.</small></p>"`
  - `@dataclass QualityResult: passed: bool, failures: list[str]`
  - `local_checks(a: Article) -> list[str]` — 결정적 검사: 분량 2,000~3,500자, `<h2>` 4~6개, 표/목록 유무, "자주 묻는 질문" 또는 "FAQ" 포함, DISCLAIMER 포함, `grounded=False`인데 숫자 패턴(`\d+\s*(만\s*)?원`, `\d+(\.\d+)?\s*%`, `\d{4}년`, `\d+월\s*\d+일`) 존재 시 실패
  - `check_article(a: Article, h: History, llm: GeminiClient) -> QualityResult` — local_checks + `is_duplicate(a.topic)` + LLM 채점 1회(출처 근거, 1년 초과 출처, 금지 주제·과장 표현, 제목-본문 일치, 반복 문장). LLM 응답 `{"passed": bool, "failures": [str]}`. LLM 호출은 local_checks 통과 시에만(한도 절약)

프롬프트 문구는 `prompts.py`에 상수로 두고 세부는 구현자 재량. 반드시 포함: 분량·구조 규칙, 정확성 규칙(Global Constraints), 금지 주제, JSON 출력 형식, 오늘 날짜(`YYYY년 M월`).

- [ ] **Step 1: 실패하는 테스트 작성** (가짜 llm 사용, 기준 통과용 HTML 픽스처 `tests/fixtures/good_article.html` 작성)
  - `test_write_article_appends_sources_and_disclaimer`: sources 2개 → html에 두 uri와 DISCLAIMER 포함
  - `test_write_article_feedback_in_prompt`: feedback `["분량 부족"]` → 가짜 llm이 받은 프롬프트에 "분량 부족" 포함
  - `test_local_checks_pass_on_good_fixture`: `[]`
  - `test_local_checks_too_short` / `test_local_checks_h2_count` (3개 → 실패)
  - `test_numbers_without_grounding_fail`: grounded=False, 본문에 `"최대 70만원"` → 실패 사유 포함
  - `test_numbers_with_grounding_ok_locally`: grounded=True, 동일 본문 → 수치 관련 실패 없음
  - `test_check_article_skips_llm_when_local_fails`: 가짜 llm 호출 0회
  - `test_check_article_duplicate_fails`
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현**
- [ ] **Step 4: 통과 확인** — 9 passed
- [ ] **Step 5: 커밋** — `feat: 글 작성과 자동 품질 점검`

### Task 6: 블로거 발행 클라이언트

**Files:**
- Create: `src/blogbot/blogger.py`, `tests/test_blogger.py`

**Interfaces:**
- Consumes: `Article` (Task 5)
- Produces:
  - `class BloggerError(Exception)` — 토큰·시크릿 미포함
  - `class BloggerClient: __init__(client_id, client_secret, refresh_token, blog_id, session=requests.Session())`
  - `access_token() -> str` — `POST https://oauth2.googleapis.com/token` (`grant_type=refresh_token`), 캐시. `invalid_grant`면 `BloggerError("refresh token 만료/폐기: setup-guide 5단계를 다시 진행하세요")`
  - `publish(a: Article) -> str` — `POST https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/` body `{"title","content","labels"}`, 반환 `url`
  - `recent_titles(n: int = 20) -> list[str]` — `GET .../posts?maxResults=n&fetchBodies=false`

- [ ] **Step 1: 실패하는 테스트 작성** (가짜 session)
  - `test_publish_sends_title_labels_returns_url`
  - `test_access_token_cached`: publish 2회 → 토큰 요청 1회
  - `test_invalid_grant_message`: 메시지에 refresh_token 값 없음, "setup-guide" 포함
  - `test_recent_titles_parses_items` (items 없음 → `[]`)
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현** — 429/5xx는 Task 3과 같은 백오프로 최대 3회 재시도
- [ ] **Step 4: 통과 확인** — 4 passed
- [ ] **Step 5: 커밋** — `feat: 블로거 발행 클라이언트`

### Task 7: 실행 흐름 (main)

**Files:**
- Create: `src/blogbot/main.py`, `src/blogbot/__main__.py`, `tests/test_main.py`

**Interfaces:**
- Consumes: Task 2~6 전부
- Produces:
  - `run(*, llm, blogger, history_path: Path, seeds_path: Path, today: date, dry_run: bool = False) -> int` — 반환 종료코드
  - CLI: `python -m blogbot [--dry-run]` — 환경변수로 클라이언트 생성 후 `run` 호출. dry-run은 발행 대신 제목·HTML을 `output/preview.html`에 저장하고 기록 변경 안 함(단 Blogger 자격 없으면 recent_titles 생략)

흐름: 기록 로드 → `recent_titles` 병합(실패해도 계속) → 후보 생성 → 주제 선정 → 작성 → 점검 → 미달 시 피드백 넣어 재작성 1회 → 점검 → 통과면 발행·기록 추가·`consecutive_failures=0`, 아니면 `consecutive_failures += 1` → `last_run` 갱신·저장 → `consecutive_failures >= 3`이면 1, 아니면 0 반환. `LLMError`/`BloggerError`는 회차 실패로 처리하고 메시지만 로그(트레이스백에 비밀값 없음).

- [ ] **Step 1: 실패하는 테스트 작성** (전부 가짜 객체)
  - `test_happy_path_publishes_and_records`: 반환 0, 기록 1개, failures 0, last_run 갱신
  - `test_rewrite_once_then_publish`: 첫 점검 실패, 두 번째 통과 → 발행 1회, 작성 2회
  - `test_fail_twice_skips`: 발행 0회, failures +1, 반환 0
  - `test_third_consecutive_failure_returns_1`: 기존 failures 2 + 실패 → 반환 1
  - `test_llm_quota_error_counts_failure`: llm이 `LLMError` → failures +1, 예외 전파 안 함
  - `test_recent_titles_error_ignored`
  - `test_dry_run_does_not_publish_or_save`
- [ ] **Step 2: 실패 확인**
- [ ] **Step 3: 구현** — 로그는 표준 `logging`, INFO 레벨
- [ ] **Step 4: 전체 테스트** — `pytest -q` → 전부 통과
- [ ] **Step 5: 실제 Gemini로 dry-run (사용자 API 키 받은 뒤)** — `GEMINI_API_KEY=... .venv/Scripts/python -m blogbot --dry-run` → `output/preview.html` 생성, 2,000자 이상, 참고 자료·면책 문구 포함. 키가 아직 없으면 이 단계는 Task 9 이후로 미루고 그 사실을 보고
- [ ] **Step 6: 커밋** — `feat: 실행 흐름` (`output/`은 .gitignore에 추가)

### Task 8: GitHub Actions 워크플로

**Files:**
- Create: `.github/workflows/publish.yml`, `.github/workflows/test.yml`

**Interfaces:**
- Consumes: CLI `python -m blogbot` (Task 7), Secrets 5개(Global Constraints)

`publish.yml` 요건: `on: schedule: [{cron: "0 23 * * *"}, {cron: "0 10 * * *"}]` + `workflow_dispatch`; `permissions: contents: write`; `concurrency: publish`(동시 실행 방지); Python 3.12 설치 → `pip install -r requirements.txt` → `python -m blogbot` (Secrets를 env로 전달) → `if: always()`로 `data/history.json` 변경 시 `github-actions[bot]` 이름으로 커밋·푸시(메시지 `chore: 발행 기록 갱신 [skip ci]`). 봇 종료코드 1이면 워크플로 실패 → GitHub 기본 이메일 알림.
`test.yml`: push 시 `pytest -q`.

- [ ] **Step 1: 워크플로 작성**
- [ ] **Step 2: 문법 검증** — `.venv/Scripts/python -c "import yaml,sys;[yaml.safe_load(open(f,encoding='utf-8')) for f in sys.argv[1:]]" .github/workflows/publish.yml .github/workflows/test.yml` → 오류 없음. cron 두 개가 KST 08:00/19:00에 해당함을 주석으로 명시
- [ ] **Step 3: 커밋** — `ci: 예약 발행 워크플로`

### Task 9: 사용자 설정 안내서

**Files:**
- Create: `docs/setup-guide.md`, `README.md`

`docs/setup-guide.md`(한국어, 클릭 순서대로, 각 단계 끝에 "Claude에게 전달할 값" 표시):
1. 구글 블로거 블로그 만들기 → 블로그 ID(관리 화면 URL의 `blogID=` 숫자)
2. Google AI Studio에서 Gemini API 키 발급(결제 연결 금지 경고)
3. Google Cloud 프로젝트 → Blogger API v3 사용 설정 → OAuth 동의 화면(외부, 본인 이메일을 테스트 사용자로 추가 후 **프로덕션으로 게시** — 7일 만료 방지 이유 설명) → OAuth 클라이언트 ID(웹 애플리케이션, 승인된 리디렉션 URI `https://developers.google.com/oauthplayground`)
4. OAuth Playground: 톱니바퀴 → "Use your own OAuth credentials" → 범위 `https://www.googleapis.com/auth/blogger` → 승인(미인증 앱 경고에서 "고급 → 이동") → refresh token 복사
5. GitHub 가입 → 새 **공개** 저장소 생성 → (Claude가 push 명령 안내 또는 사용자가 `gh auth login` 후 Claude가 push) → Settings › Secrets and variables › Actions에 5개 입력 → Actions 탭에서 `publish` 수동 실행해 첫 글 확인
6. 글 20~30편 후 블로거 "수익" 메뉴에서 애드센스 신청(실명·주소·계좌)
- 문제 해결: 인증 실패 시 4단계 재진행, 워크플로가 멈췄을 때 확인법

`README.md`: 무엇을 하는지 3줄, 로컬 테스트 명령, 설정 파일 위치.

- [ ] **Step 1: 문서 작성**
- [ ] **Step 2: 안내서 단계와 코드의 환경변수 이름·OAuth 범위·리디렉션 URI 일치 확인** — `grep -n "BLOGGER_\|GEMINI_" -r src .github docs`로 5개 이름이 세 곳에서 같음
- [ ] **Step 3: 커밋** — `docs: 사용자 설정 안내서`
