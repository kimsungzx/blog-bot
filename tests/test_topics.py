import random

import requests

from blogbot.history import History
from blogbot.llm import LLMResult
from blogbot.topics import build_candidates, expand_autocomplete, load_seeds, pick_topic

SEEDS = """
categories:
  - name: 정부지원금
    weight: 3
    keywords: [부모급여]
  - name: 세금
    weight: 1
    keywords: [연말정산]
    boost_months: {1: 3, 2: 3, 5: 3}
"""


class FakeResp:
    def __init__(self, payload=None, status=200, text=""):
        self._payload, self.status_code, self.text = payload, status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeLLM:
    def __init__(self, text):
        self.text, self.prompts = text, []

    def generate(self, prompt, grounding=False):
        self.prompts.append(prompt)
        return LLMResult(text=self.text)


def seeds_file(tmp_path):
    p = tmp_path / "seeds.yaml"
    p.write_text(SEEDS, encoding="utf-8")
    return p


def test_load_seeds_boost(tmp_path):
    jan = dict(load_seeds(seeds_file(tmp_path), 1))
    jun = dict(load_seeds(seeds_file(tmp_path), 6))
    assert jan["연말정산"] == 3
    assert jun["연말정산"] == 1
    assert jun["부모급여"] == 3


def test_autocomplete_parses():
    get = lambda url, params=None, timeout=None: FakeResp(["청년", ["청년도약계좌", "청년월세지원"]])
    assert expand_autocomplete("청년", get=get) == ["청년도약계좌", "청년월세지원"]


def test_autocomplete_blocked_returns_empty():
    assert expand_autocomplete("x", get=lambda *a, **k: FakeResp(None, text="<html>")) == []
    assert expand_autocomplete("x", get=lambda *a, **k: FakeResp(None, status=429)) == []

    def boom(*a, **k):
        raise requests.Timeout()

    assert expand_autocomplete("x", get=boom) == []


def test_build_candidates_excludes_duplicates(monkeypatch):
    import blogbot.topics as t

    monkeypatch.setattr(t, "expand_autocomplete", lambda kw: ["부모급여 신청방법", "부모급여 지급일"])
    h = History(posts=[{"title": "", "topic": "부모급여 신청 방법", "url": "", "published_at": ""}])
    cands = build_candidates([("부모급여", 3.0)], h, rng=random.Random(0))
    assert "부모급여 신청방법" not in cands
    assert "부모급여 지급일" in cands
    assert len(cands) == len(set(cands))


def test_pick_topic_falls_back_to_first():
    assert pick_topic(["가", "나"], FakeLLM('{"topic": "다"}')) == "가"
    assert pick_topic(["가", "나"], FakeLLM('{"topic": "나"}')) == "나"
