"""How well does requirement extraction work on the cached real postings?

Usage: python scripts/check_requirements.py [company ...]
(run scripts/cache_collection.py first)
"""

import random
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from cache_collection import load  # noqa: E402
from jobmatcher.text import extract_requirement_lines, keep_meaningful  # noqa: E402

postings = load()
if sys.argv[1:]:
    postings = [p for p in postings if p.company.lower() in {a.lower() for a in sys.argv[1:]}]

methods, counts, examples = Counter(), [], {}
for p in postings:
    if p.requirement_lines:  # Lever already gave them
        lines, method = keep_meaningful(p.requirement_lines), "source"
    else:
        lines, method = extract_requirement_lines(p.description_html)
    methods[method] += 1
    counts.append(len(lines))
    examples.setdefault(method, []).append((p, lines))

print(f"{len(postings)} postings")
for method, n in methods.most_common():
    print(f"  {method:10} {n:6}  ({n / len(postings):.0%})")
print(f"requirement lines per posting: median {statistics.median(counts)}, max {max(counts)}")

random.seed(1)
for method in ("heading", "bullets", "sentences"):
    if examples.get(method):
        p, lines = random.choice(examples[method])
        print(f"\n[{method}] {p.company}: {p.title}")
        for line in lines[:5]:
            print(f"   - {line[:110]}")
