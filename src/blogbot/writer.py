"""Gemini로 블로그 글 작성, 참고 자료·면책 문구 부착."""
from __future__ import annotations

import html as htmllib
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser

import requests

from .llm import LLMError, Source, parse_json_response
from .prompts import _ARTICLE_COMMON, ACCURACY_GROUNDED, ACCURACY_NO_NUMBERS, FEEDBACK_BLOCK

FOOTER_MARK = "<!--blogbot-footer-->"
DISCLAIMER = (
    "<p><small>이 글은 정보 제공 목적으로 작성되었으며, 제도 내용은 변경될 수 있습니다. "
    "신청 전 반드시 해당 기관 공식 사이트에서 최신 내용을 확인하세요.</small></p>"
)
MAX_SOURCES = 5
ALLOWED_TAGS = {"h2", "h3", "p", "ul", "ol", "li", "table", "thead", "tbody", "tr", "th", "td", "strong", "em", "br"}
DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math"}


class _Sanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in DROP_CONTENT_TAGS:
            self.skip += 1
        elif not self.skip and tag in ALLOWED_TAGS:
            self.out.append(f"<{tag}>")

    def handle_startendtag(self, tag, attrs):
        if not self.skip and tag == "br":
            self.out.append("<br>")

    def handle_endtag(self, tag):
        if tag in DROP_CONTENT_TAGS:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in ALLOWED_TAGS and tag != "br":
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(htmllib.escape(data, quote=False))


def sanitize_html(body: str) -> str:
    """허용 태그만 남기고 모든 속성·스크립트를 제거한다."""
    s = _Sanitizer()
    s.feed(body)
    s.close()
    return "".join(s.out)


def resolve_sources(sources: list[Source], head=None) -> list[Source]:
    """그라운딩 리디렉트 링크를 실제 주소로 바꾼다. 실패하면 원래 주소를 유지."""
    head = head or requests.head
    out = []
    for s in sources[:MAX_SOURCES * 2]:
        uri = s.uri
        try:
            final = head(s.uri, allow_redirects=True, timeout=10).url
            if isinstance(final, str) and final.startswith(("http://", "https://")):
                uri = final
        except Exception:
            pass
        out.append(Source(title=s.title, uri=uri))
    return out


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
        sources, grounded = resolve_sources(result.sources), True

    data = parse_json_response(result.text)
    title, body = data.get("title"), data.get("html")
    if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
        raise LLMError("AI 응답에 제목 또는 본문이 없습니다")
    labels = [str(l).strip() for l in data.get("labels") or [] if str(l).strip()][:3]
    return Article(
        title=title.strip(),
        html=assemble_html(sanitize_html(body.strip()), sources),
        labels=labels,
        sources=sources,
        grounded=grounded,
        topic=topic,
    )
