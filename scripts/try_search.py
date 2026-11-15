"""Search the real job store with a resume PDF and print the top matches.

Usage: python scripts/try_search.py path/to/resume.pdf [--state IL] [--threshold 0.5] [--top 10]
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobmatcher import matcher  # noqa: E402
from jobmatcher.search import SearchService  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("resume")
    parser.add_argument("--state")
    parser.add_argument("--threshold", type=float, default=matcher.THRESHOLD)
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()

    matcher.THRESHOLD = args.threshold
    service = SearchService()
    result = service.search(Path(args.resume).read_bytes(), state=args.state, top_n=args.top)
    print(f"{Path(args.resume).name}: {len(result.resume_lines)} resume lines, "
          f"{result.jobs_searched} jobs searched, threshold {args.threshold}")
    for i, m in enumerate(result.matches, 1):
        job = m.job
        print(f"\n{i:2}. {m.label:7} {m.covered}/{m.total} ({m.score:.0%}, avg {m.average_similarity:.2f})  "
              f"{job['title']} | {job['company']} | {', '.join(job['locations'])[:40]}")
        for requirement, resume_line, sim in m.covered_lines[:2]:
            print(f"      + {sim:.2f} {requirement[:70]}  <-  {resume_line[:40]}")
        for requirement in m.missing_lines[:1]:
            print(f"      - missing: {requirement[:80]}")


if __name__ == "__main__":
    main()
