"""발행 기록(data/history.json) 관리."""
from __future__ import annotations

import difflib
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class History:
    posts: list[dict] = field(default_factory=list)
    consecutive_failures: int = 0
    last_run: str | None = None


def load_history(path: Path) -> History:
    path = Path(path)
    if not path.exists():
        return History()
    raw_bytes = path.read_bytes()
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
        return History(
            posts=[p for p in data.get("posts", []) if isinstance(p, dict)],
            consecutive_failures=int(data.get("consecutive_failures", 0)),
            last_run=data.get("last_run"),
        )
    except (ValueError, AttributeError, TypeError):  # UnicodeDecodeError는 ValueError 하위
        backup = path.with_name(path.name + ".bak")
        backup.write_bytes(raw_bytes)
        log.warning("기록 파일이 손상되어 %s 로 백업하고 새로 시작합니다", backup.name)
        return History()


def save_history(path: Path, h: History) -> None:
    Path(path).write_text(json.dumps(asdict(h), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s or "").lower()


def is_duplicate(topic: str, h: History, threshold: float = 0.6) -> bool:
    target = _norm(topic)
    if not target:
        return False
    for p in h.posts:
        for existing in (p.get("topic", ""), p.get("title", "")):
            e = _norm(str(existing))
            if not e:
                continue
            if len(target) >= 4 and (target in e or e in target):
                return True
            if difflib.SequenceMatcher(None, target, e).ratio() >= threshold:
                return True
    return False


def merge_remote_titles(h: History, titles: list[str]) -> None:
    known = {p.get("title") for p in h.posts}
    for t in titles:
        if t and t not in known:
            h.posts.append({"title": t, "topic": t, "url": "", "published_at": ""})
            known.add(t)
