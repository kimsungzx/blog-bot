# blogbot

하루 2회(08:00 / 19:00 KST) GitHub Actions에서 실행되어, 고수익 주제를 고르고
Gemini 무료 API로 글을 쓴 뒤 자동 품질 점검을 통과한 글만 구글 블로거에 발행합니다.

- 처음 설정: [docs/setup-guide.md](docs/setup-guide.md)
- 설계: [docs/superpowers/specs/2026-11-29-ai-blog-automation-design.md](docs/superpowers/specs/2026-11-29-ai-blog-automation-design.md)

## 설정 파일

- `data/seeds.yaml` — 주제 시드 키워드와 카테고리별 가중치, 월별 가중치
- `data/history.json` — 발행 기록 (워크플로가 자동 갱신)
- `.github/workflows/publish.yml` — 발행 시각(cron)
- 저장소 변수 `GEMINI_MODEL` (선택) — 사용할 Gemini 모델. 비우면 `gemini-2.5-flash`

## 로컬 테스트

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -e .
.venv/Scripts/python -m pytest -q
# 실제 Gemini로 글만 생성 (발행 안 함, output/preview.html)
GEMINI_API_KEY=... .venv/Scripts/python -m blogbot --dry-run
```
