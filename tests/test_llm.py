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


def test_grounding_quota_exhausted_falls_back_to_plain_immediately():
    seen = []

    def ok(grounding):
        seen.append(grounding)
        return LLMResult(text="t")

    sleeps = []
    c = make_client([api_error(429), ok], sleeps)
    r = c.generate("p", grounding=True)
    assert seen == [False] and r.grounded is False and sleeps == []


def test_sdk_client_has_timeout(monkeypatch):
    from google import genai

    captured = {}

    class FakeClient:
        def __init__(self, **kw):
            captured.update(kw)

    monkeypatch.setattr(genai, "Client", FakeClient)
    GeminiClient(api_key=KEY, model="m")._sdk()
    assert captured["http_options"].timeout == 120_000


def test_choose_model_prefers_newest_stable_flash_lite():
    from blogbot.llm import choose_model

    names = [
        "models/gemini-2.0-flash", "models/gemini-3.5-flash-lite", "models/gemini-3.8-flash",
        "models/gemini-3.9-flash-preview-11-2026", "models/gemini-3.8-flash-image", "models/gemini-3.8-pro",
        "models/text-embedding-004",
    ]
    assert choose_model(names) == "gemini-3.5-flash-lite"


def test_choose_model_falls_back_to_flash():
    from blogbot.llm import choose_model

    assert choose_model(["models/gemini-3.8-flash", "models/gemini-3.6-flash", "models/gemini-3.8-pro"]) == "gemini-3.8-flash"
    assert choose_model(["models/gemini-3.8-pro"]) is None


def test_model_not_found_switches_to_available_model():
    seen = []

    def ok(grounding):
        return LLMResult(text="t")

    c = make_client([api_error(404, "model not found"), ok], [])
    c._list_model_names = lambda: ["models/gemini-3.8-flash"]
    orig_call = c._call

    def tracking(prompt, grounding):
        seen.append(c.model)
        return orig_call(prompt, grounding)

    c._call = tracking
    c.generate("p")
    assert seen == ["m", "gemini-3.8-flash"] and c.model == "gemini-3.8-flash"


def test_model_not_found_without_alternative_raises():
    c = make_client([api_error(404)], [])
    c._list_model_names = lambda: []
    with pytest.raises(LLMError):
        c.generate("p")
