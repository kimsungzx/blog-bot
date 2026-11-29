import json
from datetime import date

import pytest

import blogbot.topics as topics
from blogbot.blogger import BloggerError
from blogbot.history import History, load_history, save_history
from blogbot.llm import LLMError, LLMResult, Source
from blogbot.main import run
from tests.helpers import good_body

TODAY = date(2026, 11, 29)


class RouterLLM:
    """프롬프트 종류(주제/작성/검수)에 따라 응답하는 가짜 Gemini."""

    def __init__(self, verdicts=("pass",), body=None, error=None):
        self.verdicts = list(verdicts)
        self.body = body or good_body()
        self.error = error
        self.kinds = []

    def generate(self, prompt, grounding=False):
        if self.error:
            raise self.error
        if "편집장" in prompt:
            self.kinds.append("pick")
            return LLMResult(text=json.dumps({"topic": "부모급여"}, ensure_ascii=False))
        if "검수자" in prompt:
            self.kinds.append("check")
            v = self.verdicts.pop(0)
            ok = v == "pass"
            return LLMResult(text=json.dumps({"passed": ok, "failures": [] if ok else ["문제"]}, ensure_ascii=False))
        self.kinds.append("write")
        art = {"title": "부모급여 신청 방법 총정리", "labels": ["정부지원금"], "html": self.body}
        return LLMResult(text=json.dumps(art, ensure_ascii=False), sources=[Source("복지로", "https://x")], grounded=True)


class FakeBlogger:
    def __init__(self, titles_error=None, publish_error=None):
        self.published = []
        self.titles_error, self.publish_error = titles_error, publish_error

    def recent_titles(self, n=20):
        if self.titles_error:
            raise self.titles_error
        self.calls = getattr(self, "calls", []) + ["recent"]
        return []

    def all_titles(self):
        if self.titles_error:
            raise self.titles_error
        self.calls = getattr(self, "calls", []) + ["all"]
        return []

    def publish(self, a):
        if self.publish_error:
            raise self.publish_error
        self.published.append(a)
        return "https://blog/p1"


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(topics, "expand_autocomplete", lambda kw: [])
    seeds = tmp_path / "seeds.yaml"
    seeds.write_text("categories:\n  - name: a\n    weight: 1\n    keywords: [부모급여]\n", encoding="utf-8")
    return {"history_path": tmp_path / "history.json", "seeds_path": seeds, "preview_path": tmp_path / "out" / "preview.html"}


def go(paths, llm, blogger, **kw):
    return run(llm=llm, blogger=blogger, today=TODAY, **paths, **kw)


def test_happy_path_publishes_and_records(paths):
    b = FakeBlogger()
    assert go(paths, RouterLLM(), b) == 0
    h = load_history(paths["history_path"])
    assert len(b.published) == 1
    assert h.posts[0]["url"] == "https://blog/p1" and h.posts[0]["topic"] == "부모급여"
    assert h.consecutive_failures == 0 and h.last_run


def test_rewrite_once_then_publish(paths):
    llm, b = RouterLLM(verdicts=["fail", "pass"]), FakeBlogger()
    assert go(paths, llm, b) == 0
    assert len(b.published) == 1 and llm.kinds.count("write") == 2


def test_rewrite_prompt_contains_feedback(paths, monkeypatch):
    seen = []
    import blogbot.main as m

    real = m.write_article
    monkeypatch.setattr(m, "write_article", lambda t, l, d, feedback=None: seen.append(feedback) or real(t, l, d, feedback))
    go(paths, RouterLLM(verdicts=["fail", "pass"]), FakeBlogger())
    assert seen == [None, ["문제"]]


def test_fail_twice_skips(paths):
    b = FakeBlogger()
    assert go(paths, RouterLLM(verdicts=["fail", "fail"]), b) == 0
    assert b.published == [] and load_history(paths["history_path"]).consecutive_failures == 1


def test_third_consecutive_failure_returns_1(paths):
    save_history(paths["history_path"], History(consecutive_failures=2))
    assert go(paths, RouterLLM(verdicts=["fail", "fail"]), FakeBlogger()) == 1
    assert load_history(paths["history_path"]).consecutive_failures == 3


def test_llm_quota_error_counts_failure(paths):
    assert go(paths, RouterLLM(error=LLMError("Gemini 호출 실패 (HTTP 429)")), FakeBlogger()) == 0
    h = load_history(paths["history_path"])
    assert h.consecutive_failures == 1 and h.last_run


def test_publish_error_counts_failure(paths):
    assert go(paths, RouterLLM(), FakeBlogger(publish_error=BloggerError("x"))) == 0
    assert load_history(paths["history_path"]).consecutive_failures == 1


def test_recent_titles_error_ignored(paths):
    b = FakeBlogger(titles_error=BloggerError("down"))
    assert go(paths, RouterLLM(), b) == 0 and len(b.published) == 1


def test_success_resets_failures(paths):
    save_history(paths["history_path"], History(consecutive_failures=2))
    go(paths, RouterLLM(), FakeBlogger())
    assert load_history(paths["history_path"]).consecutive_failures == 0


def test_dry_run_does_not_publish_or_save(paths):
    b = FakeBlogger()
    assert go(paths, RouterLLM(), b, dry_run=True) == 0
    assert b.published == [] and not paths["history_path"].exists()
    assert "부모급여 신청 방법 총정리" in paths["preview_path"].read_text(encoding="utf-8")


def test_dry_run_without_blogger(paths):
    assert go(paths, RouterLLM(), None, dry_run=True) == 0


def test_empty_history_recovers_all_titles(paths):
    b = FakeBlogger()
    go(paths, RouterLLM(), b)
    assert b.calls == ["all"]
    b2 = FakeBlogger()
    go(paths, RouterLLM(), b2)
    assert b2.calls == ["recent"]
