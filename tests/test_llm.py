import pytest
from google.genai import errors

from blogbot.llm import GeminiClient, LLMError, LLMResult, Source, parse_json_response

KEY = "SECRET-KEY-123"


def api_error(code, msg="err"):
    return errors.APIError(code, {"error": {"code": code, "message": msg, "status": "X"}})


def make_client(calls, sleeps):
    c = GeminiClient(api_key=KEY, model="m", sleep=sleeps.append)

    def fake_call(prompt, grounding):
        item = calls.pop(0)
        if isinstance(item, Exception):
            raise item
        return item(grounding) if callable(item) else item

    c._call = fake_call
    return c


def test_parse_json_plain():
    assert parse_json_response('{"a": 1}') == {"a": 1}


def test_parse_json_fenced():
    assert parse_json_response('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_json_with_chatter():
    assert parse_json_response('다음은 결과입니다:\n{"제목": "x"}\n끝') == {"제목": "x"}


def test_parse_json_invalid_raises():
    with pytest.raises(LLMError):
        parse_json_response("그냥 문장")


def test_retry_then_success():
    ok = LLMResult(text="t", sources=[], grounded=False)
    sleeps = []
    c = make_client([api_error(429), api_error(503), ok], sleeps)
    assert c.generate("p") == ok
    assert sleeps == [1, 2]


def test_retry_exhausted_raises_llmerror():
    sleeps = []
    c = make_client([api_error(429, f"bad key {KEY}")] * 4, sleeps)
    with pytest.raises(LLMError) as ei:
        c.generate("p")
    assert KEY not in str(ei.value)
    assert sleeps == [1, 2, 4]


def test_grounding_unavailable_falls_back():
    seen = []

    def ok(grounding):
        seen.append(grounding)
        return LLMResult(text="t", sources=[], grounded=False)

    c = make_client([api_error(400, "Search grounding is not supported"), ok], [])
    r = c.generate("p", grounding=True)
    assert seen == [False]
    assert r.grounded is False


def test_source_dataclass():
    assert Source(title="a", uri="b").uri == "b"


def test_grounding_quota_exhausted_falls_back_to_plain():
    seen = []

    def ok(grounding):
        seen.append(grounding)
        return LLMResult(text="t")

    sleeps = []
    c = make_client([api_error(429)] * 4 + [ok], sleeps)
    r = c.generate("p", grounding=True)
    assert seen == [False] and r.grounded is False


def test_sdk_client_has_timeout(monkeypatch):
    from google import genai

    captured = {}

    class FakeClient:
        def __init__(self, **kw):
            captured.update(kw)

    monkeypatch.setattr(genai, "Client", FakeClient)
    GeminiClient(api_key=KEY, model="m")._sdk()
    assert captured["http_options"].timeout == 120_000
