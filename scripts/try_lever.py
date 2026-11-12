"""Run the Lever adapter against real boards and summarise what came back.

Usage: python scripts/try_lever.py [site ...]
"""

import logging
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobmatcher.sources import lever  # noqa: E402
from jobmatcher.sources.http import SourceError  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

sites = sys.argv[1:] or ["palantir", "spotify", "zoox"]
for site in sites:
    try:
        postings = lever.fetch_company(site)
    except SourceError as error:
        print(f"\n{site}: FAILED: {error}")
        continue
    with_lines = [p for p in postings if p.requirement_lines]
    remote = Counter(p.remote for p in postings)
    print(f"\n{site}: {len(postings)} postings, {len(with_lines)} with requirement lines from Lever's sections")
    print(f"  remote: {remote[True]} yes, {remote[False]} no, {remote[None]} not stated")
    if with_lines:
        p = with_lines[0]
        print(f"  example: {p.title} | {', '.join(p.locations)}")
        for line in p.requirement_lines[:4]:
            print(f"    - {line}")
