"""고수익 주제 선정: 시드 키워드 + 구글 자동완성 + 중복 제거 + Gemini 선별."""
from __future__ import annotations

import logging
import random
from pathlib import Path

import requests
import yaml

from .history import History, is_duplicate
from .llm import LLMError, parse_json_response
from .prompts import PICK_TOPIC_PROMPT

log = logging.getLogger(__name__)

AUTOCOMPLETE_URL = "https://suggestqueries.google.com/complete/search"


def load_seeds(path: Path, month: int) -> list[tuple[str, float]]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: list[tuple[str, float]] = []
    for cat in data.get("categories", []):
        weight = float(cat.get("weight", 1))
        weight *= float((cat.get("boost_months") or {}).get(month, 1))
        out.extend((str(kw), weight) for kw in cat.get("keywords", []))
    return out


def expand_autocomplete(keyword: str, get=requests.get) -> list[str]:
    try:
        resp = get(AUTOCOMPLETE_URL, params={"client": "firefox", "hl": "ko", "q": keyword}, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        return [str(s) for s in data[1] if isinstance(s, str) and s.strip()]
    except Exception:
        return []


def build_candidates(seeds: list[tuple[str, float]], h: History, sample: int = 8, rng=random) -> list[str]:
    pool = list(seeds)
    picked: list[str] = []
    while pool and len(picked) < sample:
        kw = rng.choices(pool, weights=[w for _, w in pool], k=1)[0]
        pool.remove(kw)
        picked.append(kw[0])

    candidates: list[str] = []
    for kw in picked:
        for c in [kw, *expand_autocomplete(kw)]:
            c = c.strip()
            if c and c not in candidates and not is_duplicate(c, h):
                candidates.append(c)
    return candidates


def pick_topic(candidates: list[str], llm) -> str:
    listing = "\n".join(f"- {c}" for c in candidates)
    try:
        result = llm.generate(PICK_TOPIC_PROMPT.format(candidates=listing))
        topic = str(parse_json_response(result.text).get("topic", "")).strip()
    except LLMError as e:
        log.warning("주제 선별 실패, 첫 후보 사용: %s", e)
        return candidates[0]
    return topic if topic in candidates else candidates[0]
