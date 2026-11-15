"""Collect once and save every RawPosting to data/cache/postings.jsonl.

Development helper: the Processor can then be tried on the saved postings over
and over without calling 63 job boards each time. The cache is not committed.

Usage: python scripts/cache_collection.py
"""

import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jobmatcher.collector import collect, load_companies  # noqa: E402
from jobmatcher.postings import RawPosting  # noqa: E402

CACHE = ROOT / "data" / "cache" / "postings.jsonl"


def save():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    report = collect(load_companies())
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as file:
        for posting in report.postings:
            file.write(json.dumps(posting.to_dict()) + "\n")
    print(report.summary())
    print(f"saved to {CACHE}")


def load():
    """Read the cached postings back (used by other dev scripts)."""
    with open(CACHE, encoding="utf-8") as file:
        return [RawPosting.from_dict(json.loads(line)) for line in file]


if __name__ == "__main__":
    save()
