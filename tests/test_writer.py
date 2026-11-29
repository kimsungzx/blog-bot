import json
from datetime import date

import pytest

from blogbot.llm import LLMError, LLMResult, Source
from blogbot.writer import DISCLAIMER, FOOTER_MARK, write_article
from tests.helpers import FakeLLM, good_body

TODAY = date(2026, 11, 29)


def article_json(html="<p>본문</p>"):
    return json.dumps({"title": "부모급여 신청 방법", "labels": ["정부지원금"], "html": html}, ensure_ascii=False)


def test_write_article_appends_sources_and_disclaimer():
    srcs = [Source("복지로", "https://a.example/1"), Source("정부24", "https://b.example/2")]
    llm = FakeLLM(LLMResult(text=article_json(), sources=srcs, grounded=True))
    a = write_article("부모급여", llm, TODAY)
    assert a.grounded and a.sources == srcs
    assert "https://a.example/1" in a.html and "https://b.example/2" in a.html
    assert a.html.index(FOOTER_MARK) < a.html.index(DISCLAIMER)
    assert a.title == "부모급여 신청 방법" and a.labels == ["정부지원금"] and a.topic == "부모급여"
    assert llm.calls[0][1] is True  # 그라운딩 요청


def test_write_article_feedback_in_prompt():
    llm = FakeLLM(LLMResult(text=article_json(), sources=[Source("t", "u")], grounded=True))
    write_article("부모급여", llm, TODAY, feedback=["분량 부족"])
    assert "분량 부족" in llm.calls[0][0]
    assert "2026년 11월" in llm.calls[0][0]


def test_write_article_ungrounded_rewrites_without_numbers():
    llm = FakeLLM(LLMResult(text=article_json(), grounded=False), LLMResult(text=article_json()))
    a = write_article("부모급여", llm, TODAY)
    assert len(llm.calls) == 2
    assert llm.calls[1][1] is False
    assert "숫자" in llm.calls[1][0] or "수치" in llm.calls[1][0]
    assert a.grounded is False and a.sources == []
    assert DISCLAIMER in a.html


def test_write_article_missing_fields_raises():
    llm = FakeLLM(LLMResult(text='{"title": "x"}', sources=[Source("t", "u")], grounded=True))
    with pytest.raises(LLMError):
        write_article("부모급여", llm, TODAY)


def test_good_body_helper_is_valid_html_string():
    assert good_body().count("<h2>") == 5


def test_sanitize_strips_disallowed_tags():
    from blogbot.writer import sanitize_html

    out = sanitize_html('<p onclick="x()">안녕</p><script>alert(1)</script><iframe src="e"></iframe><h2 style="c">제목</h2>')
    assert out == "<p>안녕</p><h2>제목</h2>"


def test_write_article_sanitizes_body():
    llm = FakeLLM(LLMResult(text=article_json('<p>본문</p><script>x</script>'), sources=[Source("t", "u")], grounded=True))
    assert "<script" not in write_article("부모급여", llm, TODAY).html


def test_resolve_sources_follows_redirect():
    from blogbot.writer import resolve_sources

    class R:
        url = "https://www.bokjiro.go.kr/page"

    srcs = resolve_sources([Source("bokjiro.go.kr", "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc")],
                           head=lambda u, allow_redirects, timeout: R())
    assert srcs[0].uri == "https://www.bokjiro.go.kr/page"


def test_resolve_sources_keeps_original_on_error():
    from blogbot.writer import resolve_sources

    def boom(*a, **k):
        raise OSError()

    assert resolve_sources([Source("t", "https://orig")], head=boom)[0].uri == "https://orig"
