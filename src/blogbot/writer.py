"""Gemini로 블로그 글 작성, 참고 자료·면책 문구 부착."""
from __future__ import annotations

import html as htmllib
from dataclasses import dataclass, field
from datetime import date

from .llm import LLMError, Source, parse_json_response
from .prompts import _ARTICLE_COMMON, ACCURACY_GROUNDED, ACCURACY_NO_NUMBERS, FEEDBACK_BLOCK

FOOTER_MARK = "<!--blogbot-footer-->"
DISCLAIMER = (
    "<p><small>이 글은 정보 제공 목적으로 작성되었으며, 제도 내용은 변경될 수 있습니다. "
    "신청 전 반드시 해당 기관 공식 사이트에서 최신 내용을 확인하세요.</small></p>"
)
MAX_SOURCES = 5


@dataclass
class Article:
    title: str
    html: str
    labels: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    grounded: bool = False
    topic: str = ""


def month_label(today: date) -> str:
    return f"{today.year}년 {today.month}월"


def assemble_html(body: str, sources: list[Source]) -> str:
    footer = [FOOTER_MARK]
    seen: set[str] = set()
    items = []
    for s in sources:
        if s.uri in seen or len(items) >= MAX_SOURCES:
            continue
        seen.add(s.uri)
        items.append(
            f'<li><a href="{htmllib.escape(s.uri, quote=True)}" rel="nofollow noopener" target="_blank">'
            f"{htmllib.escape(s.title)}</a></li>"
        )
    if items:
        footer.append("<h3>참고 자료</h3><ul>" + "".join(items) + "</ul>")
    footer.append(DISCLAIMER)
    return body + "\n" + "\n".join(footer)


def _prompt(topic: str, today: date, accuracy: str, feedback: list[str] | None) -> str:
    label = month_label(today)
    fb = FEEDBACK_BLOCK.format(items="\n".join(f"- {f}" for f in feedback)) if feedback else ""
    return _ARTICLE_COMMON.format(
        month_label=label, topic=topic, accuracy_rules=accuracy.format(month_label=label), feedback_block=fb
    )


def write_article(topic: str, llm, today: date, feedback: list[str] | None = None) -> Article:
    result = llm.generate(_prompt(topic, today, ACCURACY_GROUNDED, feedback), grounding=True)
    if not result.grounded:
        # 검색 출처를 확보하지 못함: 숫자를 쓰지 않는 모드로 다시 작성
        result = llm.generate(_prompt(topic, today, ACCURACY_NO_NUMBERS, feedback), grounding=False)
        sources: list[Source] = []
        grounded = False
    else:
        sources, grounded = result.sources, True

    data = parse_json_response(result.text)
    title, body = data.get("title"), data.get("html")
    if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
        raise LLMError("AI 응답에 제목 또는 본문이 없습니다")
    labels = [str(l).strip() for l in data.get("labels") or [] if str(l).strip()][:3]
    return Article(
        title=title.strip(),
        html=assemble_html(body.strip(), sources),
        labels=labels,
        sources=sources,
        grounded=grounded,
        topic=topic,
    )
