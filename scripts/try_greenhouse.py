"""Run the Greenhouse adapter against real boards and summarise what came back.

Usage: python scripts/try_greenhouse.py [board_token ...]
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobmatcher.sources import greenhouse  # noqa: E402
from jobmatcher.sources.http import SourceError  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

tokens = sys.argv[1:] or ["airbnb", "duolingo", "discord"]
for token in tokens:
    try:
        postings = greenhouse.fetch_company(token)
    except SourceError as error:
        print(f"\n{token}: FAILED: {error}")
        continue
    with_bullets = sum("<li>" in p.description_html for p in postings)
    print(f"\n{token}: {len(postings)} postings, {with_bullets} with <li> bullets")
    for p in postings[:3]:
        print(f"  - {p.title} | {', '.join(p.locations)} | {p.posted_at:%Y-%m-%d}" if p.posted_at
              else f"  - {p.title} | {', '.join(p.locations)}")
