"""한 회차 실행: 주제 선정 → 작성 → 점검(재작성 1회) → 발행 → 기록."""
from __future__ import annotations

import html as htmllib
import logging
from datetime import date, datetime, timezone
from pathlib import Path

from .blogger import BloggerError
from .history import load_history, merge_remote_titles, save_history
from .llm import LLMError
from .quality import check_article
from .topics import build_candidates, load_seeds, pick_topic
from .writer import write_article

log = logging.getLogger(__name__)
MAX_CONSECUTIVE_FAILURES = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _produce(llm, h, seeds_path: Path, today: date):
    """발행할 글을 만든다. 품질 미달이면 None."""
    candidates = build_candidates(load_seeds(seeds_path, today.month), h)
    if not candidates:
        log.error("쓸 수 있는 주제 후보가 없습니다 (시드가 모두 소진되었을 수 있음)")
        return None
    topic = pick_topic(candidates, llm)
    log.info("주제: %s", topic)

    article = write_article(topic, llm, today)
    result = check_article(article, h, llm, today)
    if not result.passed:
        log.info("품질 미달, 재작성: %s", result.failures)
        article = write_article(topic, llm, today, feedback=result.failures)
        result = check_article(article, h, llm, today)
    if not result.passed:
        log.warning("재작성 후에도 품질 미달, 이번 회차는 발행하지 않습니다: %s", result.failures)
        return None
    return article


def run(*, llm, blogger, history_path: Path, seeds_path: Path, today: date,
        dry_run: bool = False, preview_path: Path = Path("output/preview.html")) -> int:
    h = load_history(history_path)

    if blogger is not None:
        try:
            # 기록이 비었으면(최초 실행·손상 복구) 전체 글을, 아니면 최근 20개만 읽는다
            titles = blogger.all_titles() if not h.posts else blogger.recent_titles(20)
            merge_remote_titles(h, titles)
        except BloggerError as e:
            log.warning("최근 글 목록을 읽지 못했습니다(계속 진행): %s", e)

    try:
        article = _produce(llm, h, seeds_path, today)
        url = None
        if article is not None and dry_run:
            preview_path = Path(preview_path)
            preview_path.parent.mkdir(parents=True, exist_ok=True)
            preview_path.write_text(
                f"<!doctype html><meta charset='utf-8'><h1>{htmllib.escape(article.title)}</h1>\n{article.html}",
                encoding="utf-8",
            )
            log.info("미리보기 저장: %s (발행하지 않음)", preview_path)
            return 0
        if article is not None:
            url = blogger.publish(article)
            log.info("발행 완료: %s", url)
    except (LLMError, BloggerError) as e:
        log.error("이번 회차 실패: %s", e)
        article, url = None, None

    if dry_run:
        return 0

    if article is not None:
        h.posts.append({"title": article.title, "topic": article.topic, "url": url or "", "published_at": _now()})
        h.consecutive_failures = 0
    else:
        h.consecutive_failures += 1
    h.last_run = _now()
    save_history(history_path, h)

    if h.consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
        log.error("%d회 연속 실패했습니다. 설정을 확인하세요.", h.consecutive_failures)
        return 1
    return 0
