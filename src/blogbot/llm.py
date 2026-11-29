"""Gemini API 래퍼: 재시도, 그라운딩 폴백, JSON 파싱."""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

from google.genai import errors

log = logging.getLogger(__name__)

RETRY_CODES = {429, 500, 503}
BACKOFF = [1, 2, 4]
TIMEOUT_MS = 120_000


@dataclass
class Source:
    title: str
    uri: str


@dataclass
class LLMResult:
    text: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = False


class LLMError(Exception):
    """Gemini 호출 실패. 메시지에 비밀값을 넣지 않는다."""


def parse_json_response(text: str) -> dict:
    cleaned = re.sub(r"```(?:json)?", "", text or "")
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("AI 응답에서 JSON을 찾지 못했습니다")
    try:
        data = json.loads(cleaned[start : end + 1])
    except ValueError as e:
        raise LLMError(f"AI 응답 JSON 파싱 실패: {e.msg}") from None
    if not isinstance(data, dict):
        raise LLMError("AI 응답 JSON이 객체가 아닙니다")
    return data


class GeminiClient:
    def __init__(self, api_key: str, model: str, sleep=time.sleep):
        self._api_key = api_key
        self.model = model
        self._sleep = sleep
        self._client = None

    def _sdk(self):
        if self._client is None:
            from google import genai
            from google.genai import types

            self._client = genai.Client(api_key=self._api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        return self._client

    def _call(self, prompt: str, grounding: bool) -> LLMResult:
        from google.genai import types

        config = None
        if grounding:
            config = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())])
        resp = self._sdk().models.generate_content(model=self.model, contents=prompt, config=config)
        sources: list[Source] = []
        try:
            meta = resp.candidates[0].grounding_metadata
            for chunk in (meta.grounding_chunks or []) if meta else []:
                if chunk.web and chunk.web.uri:
                    sources.append(Source(title=chunk.web.title or chunk.web.uri, uri=chunk.web.uri))
        except (AttributeError, IndexError, TypeError):
            pass
        return LLMResult(text=resp.text or "", sources=sources, grounded=bool(sources))

    def generate(self, prompt: str, grounding: bool = False) -> LLMResult:
        attempt = 0
        while True:
            try:
                return self._call(prompt, grounding)
            except errors.APIError as e:
                code = getattr(e, "code", None)
                if grounding and code == 400:
                    log.warning("검색 그라운딩을 사용할 수 없어 일반 모드로 전환합니다")
                    grounding = False
                    continue
                if code in RETRY_CODES and attempt < len(BACKOFF):
                    log.warning("Gemini 오류 %s, %s초 후 재시도", code, BACKOFF[attempt])
                    self._sleep(BACKOFF[attempt])
                    attempt += 1
                    continue
                if grounding and code in RETRY_CODES:
                    log.warning("검색 그라운딩 한도 초과로 보여 일반 모드로 한 번 더 시도합니다")
                    grounding, attempt = False, len(BACKOFF)
                    continue
                raise LLMError(f"Gemini 호출 실패 (HTTP {code})") from None
            except Exception as e:  # 네트워크 등 예상 밖 오류: 메시지 대신 유형만 노출
                raise LLMError(f"Gemini 호출 실패 ({type(e).__name__})") from None
