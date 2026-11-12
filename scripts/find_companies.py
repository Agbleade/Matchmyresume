"""Check candidate companies against Greenhouse and Lever, and measure each board.

For every board token it tries both sources, then counts total postings, US
postings and likely entry-level postings (by title). The counts are rough
heuristics for choosing companies, not the Processor's real rules.

Usage: python scripts/find_companies.py token [token ...]
       python scripts/find_companies.py --file candidates.txt
"""

import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs"
LEVER = "https://api.lever.co/v0/postings/{}"

ENTRY_TITLE = re.compile(
    r"new grad|graduate|entry|junior|\bjr\b|associate|early career|apprentice|"
    r"campus|university|rotation|\b(?:i|1)\b\s*$|\b(?:i|1)\b\s*[,(-]",
    re.IGNORECASE,
)
SENIOR_TITLE = re.compile(r"senior|\bsr\b|staff|principal|lead|manager|director|head of|vp", re.IGNORECASE)
US_STATE = re.compile(r",\s*(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b")
US_WORDS = re.compile(r"united states|\bU\.?S\.?A?\b|remote.{0,15}\bus\b|new york|san francisco|seattle|boston|chicago|austin|los angeles|denver", re.IGNORECASE)


def jobs_for(token):
    """Return (source, [(title, locations), ...]) for the first source that has this board."""
    try:
        r = requests.get(GREENHOUSE.format(token), timeout=30)
        if r.status_code == 200:
            return "greenhouse", [(j["title"], [(j.get("location") or {}).get("name", "")]) for j in r.json().get("jobs", [])]
        r = requests.get(LEVER.format(token), params={"mode": "json"}, timeout=30)
        if r.status_code == 200 and isinstance(r.json(), list):
            return "lever", [(j.get("text", ""), (j.get("categories") or {}).get("allLocations") or []) for j in r.json()]
    except requests.RequestException:
        pass
    return None, []


def is_us(locations):
    return any(US_STATE.search(loc) or US_WORDS.search(loc) for loc in locations)


def measure(token):
    source, jobs = jobs_for(token)
    us = [(t, l) for t, l in jobs if is_us(l)]
    entry = [t for t, _ in us if ENTRY_TITLE.search(t) and not SENIOR_TITLE.search(t)]
    return token, source, len(jobs), len(us), len(entry), entry[:2]


def main(args):
    if args[:1] == ["--file"]:
        tokens = [line.split("#")[0].strip() for line in Path(args[1]).read_text().splitlines()]
        tokens = [t for t in tokens if t]
    else:
        tokens = args
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(measure, tokens))

    print(f"{'token':22} {'source':10} {'all':>5} {'US':>5} {'entry?':>6}  examples")
    for token, source, total, us, entry, examples in sorted(results, key=lambda r: -r[4]):
        print(f"{token:22} {source or 'NOT FOUND':10} {total:5} {us:5} {entry:6}  {'; '.join(examples)[:70]}")


if __name__ == "__main__":
    main(sys.argv[1:])
