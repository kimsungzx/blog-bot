from blogbot.history import History
from blogbot.quality import check_article, local_checks
from blogbot.writer import Article, assemble_html
from tests.helpers import FakeLLM, good_body


def make(body, grounded=True, topic="부모급여 신청 방법", sources=None):
    from blogbot.llm import Source

    srcs = sources if sources is not None else ([Source("복지로", "https://x")] if grounded else [])
    return Article(title="제목", html=assemble_html(body, srcs), labels=[], sources=srcs, grounded=grounded, topic=topic)


def test_local_checks_pass_on_good_body():
    assert local_checks(make(good_body())) == []


def test_local_checks_too_short():
    fails = local_checks(make(good_body(filler_chars=500)))
    assert any("분량" in f for f in fails)


def test_local_checks_too_long():
    assert any("분량" in f for f in local_checks(make(good_body(filler_chars=4000))))


def test_local_checks_h2_count():
    assert any("소제목" in f for f in local_checks(make(good_body(h2=3))))


def test_local_checks_requires_list_or_table():
    body = good_body().replace("<ul><li>항목 하나</li><li>항목 둘</li></ul>", "")
    assert any("표" in f for f in local_checks(make(body)))


def test_local_checks_requires_faq():
    assert any("FAQ" in f or "질문" in f for f in local_checks(make(good_body().replace("자주 묻는 질문", "기타"))))


def test_numbers_without_grounding_fail():
    fails = local_checks(make(good_body(extra="<p>최대 70만원까지 받습니다.</p>"), grounded=False))
    assert any("수치" in f for f in fails)


def test_numbers_with_grounding_ok_locally():
    assert local_checks(make(good_body(extra="<p>최대 70만원까지 받습니다.</p>"), grounded=True)) == []


def test_check_article_skips_llm_when_local_fails():
    llm = FakeLLM()
    r = check_article(make(good_body(h2=2)), History(), llm)
    assert not r.passed and llm.calls == []


def test_check_article_duplicate_fails():
    llm = FakeLLM()
    h = History(posts=[{"title": "", "topic": "부모급여 신청방법", "url": "", "published_at": ""}])
    r = check_article(make(good_body()), h, llm)
    assert not r.passed and any("중복" in f for f in r.failures) and llm.calls == []


def test_check_article_uses_llm_verdict():
    llm = FakeLLM('{"passed": false, "failures": ["출처 없는 수치"]}')
    r = check_article(make(good_body()), History(), llm)
    assert not r.passed and r.failures == ["출처 없는 수치"]
    assert "https://x" in llm.calls[0][0]  # 출처 목록 전달

    ok = check_article(make(good_body()), History(), FakeLLM('{"passed": true, "failures": []}'))
    assert ok.passed and ok.failures == []
