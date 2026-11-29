"""실행: python -m blogbot [--dry-run]"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .blogger import BloggerClient
from .llm import GeminiClient
from .main import run

DEFAULT_MODEL = "gemini-2.5-flash"
BLOGGER_VARS = ("BLOGGER_CLIENT_ID", "BLOGGER_CLIENT_SECRET", "BLOGGER_REFRESH_TOKEN", "BLOGGER_BLOG_ID")
KST = timezone(timedelta(hours=9))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="blogbot")
    parser.add_argument("--dry-run", action="store_true", help="발행하지 않고 output/preview.html 로 저장")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("blogbot")

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        log.error("환경변수 GEMINI_API_KEY 가 없습니다")
        return 2
    llm = GeminiClient(api_key=api_key, model=os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL)

    creds = {v: os.environ.get(v, "").strip() for v in BLOGGER_VARS}
    blogger = None
    if all(creds.values()):
        blogger = BloggerClient(*(creds[v] for v in BLOGGER_VARS))
    elif not args.dry_run:
        missing = [v for v, val in creds.items() if not val]
        log.error("블로거 환경변수가 없습니다: %s", ", ".join(missing))
        return 2

    root = Path(__file__).resolve().parents[2]
    return run(
        llm=llm,
        blogger=blogger,
        history_path=root / "data" / "history.json",
        seeds_path=root / "data" / "seeds.yaml",
        today=datetime.now(KST).date(),
        dry_run=args.dry_run,
        preview_path=root / "output" / "preview.html",
    )


if __name__ == "__main__":
    sys.exit(main())
