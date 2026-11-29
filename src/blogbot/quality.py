"""사람 검토를 대신하는 자동 품질 점검."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .history import History, is_duplicate
from .llm import parse_json_response
from .prompts import QUALITY_PROMPT
from .writer import FOOTER_MARK, Article, month_label

MIN_CHARS, MAX_CHARS = 2000, 3500
MIN_H2, MAX_H2 = 4, 6
NUMBER_PATTERNS = [
    r"\d[\d,]*\s*(?:만|억|천)?\s*원",
    r"\d+(?:\.\d+)?\s*%",
    r"\d{4}\s*년",
    r"\d{1,2}\s*월\s*\d{1,2}\s*일",
]


@dataclass
class QualityResult:
    passed: bool
    failures: list[str] = field(default_factory=list)


def _body(a: Article) -> str:
    return a.html.split(FOOTER_MARK, 1)[0]


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def local_checks(a: Article) -> list[str]:
    body = _body(a)
    text = _text(body)
    fails: list[str] = []
    n = len(text)
    if not MIN_CHARS <= n <= MAX_CHARS:
        fails.append(f"분량이 {n}자입니다. {MIN_CHARS}~{MAX_CHARS}자로 맞추세요.")
    h2 = len(re.findall(r"<h2[\s>]", body, re.I))
    if not MIN_H2 <= h2 <= MAX_H2:
        fails.append(f"<h2> 소제목이 {h2}개입니다. {MIN_H2}~{MAX_H2}개로 맞추세요.")
    if not re.search(r"<(table|ul|ol)[\s>]", body, re.I):
        fails.append("표(<table>) 또는 목록(<ul>/<ol>)을 1개 이상 넣으세요.")
    if "자주 묻는 질문" not in text and "FAQ" not in text:
        fails.append("'자주 묻는 질문'(FAQ) 섹션과 질문 3개를 넣으세요.")
    if not a.grounded and any(re.search(p, text) for p in NUMBER_PATTERNS):
        fails.append("검색 출처가 없으므로 금액·비율·연도·날짜 같은 구체적 수치를 모두 빼세요.")
    return fails


def check_article(a: Article, h: History, llm, today: date | None = None) -> QualityResult:
    fails = local_checks(a)
    if is_duplicate(a.topic, h):
        fails.append("이미 발행한 글과 주제가 중복됩니다.")
    if fails:
        return QualityResult(passed=False, failures=fails)

    sources = "\n".join(f"- {s.title}: {s.uri}" for s in a.sources) or "(없음)"
    prompt = QUALITY_PROMPT.format(
        month_label=month_label(today or date.today()), title=a.title, sources=sources, body=_body(a)
    )
    verdict = parse_json_response(llm.generate(prompt).text)
    llm_fails = [str(f) for f in verdict.get("failures") or []]
    if verdict.get("passed") is True and not llm_fails:
        return QualityResult(passed=True)
    return QualityResult(passed=False, failures=llm_fails or ["검수자가 불합격 판정"])
