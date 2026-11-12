"""Job Collector main loop: company list in, RawPostings out.

Reads the company list, hands each company to the adapter for its source, and
gathers every RawPosting into one pile for the Processor. One failing company
never stops the rest: it is recorded as failed and the loop carries on.

Companies are visited one at a time. Collection runs at 6 AM with nobody
waiting, so simple code and being gentle on the APIs matter more than speed.

Usage: python -m jobmatcher.collector [path/to/companies.csv]
"""

import csv
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

from jobmatcher.postings import RawPosting
from jobmatcher.sources import greenhouse, lever

log = logging.getLogger(__name__)

DEFAULT_COMPANIES = Path(__file__).resolve().parent.parent / "data" / "companies.csv"

# One entry per source. Adding a source means adding an adapter and one line here.
ADAPTERS = {
    "greenhouse": lambda company: greenhouse.fetch_company(company.token),
    "lever": lambda company: lever.fetch_company(company.token, company_name=company.name),
}


@dataclass(frozen=True)
class Company:
    source: str  # "greenhouse" or "lever"
    token: str  # the board name in the API address, e.g. "airbnb"
    name: str  # display name, e.g. "Airbnb"
    industry: str = ""


@dataclass
class CollectionReport:
    postings: list[RawPosting] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)  # "source/token" -> postings collected
    failed: dict[str, str] = field(default_factory=dict)  # "source/token" -> why it failed

    def summary(self) -> str:
        total = len(self.counts) + len(self.failed)
        text = f"{total} companies, {len(self.postings)} postings, {len(self.failed)} failed"
        for company, reason in self.failed.items():
            text += f"\n  failed: {company}: {reason}"
        return text


def load_companies(path=DEFAULT_COMPANIES, sources=ADAPTERS):
    """Read the company list. Bad or repeated rows are logged and skipped, never fatal."""
    companies, seen = [], set()
    with open(path, newline="", encoding="utf-8") as file:
        for line_number, row in enumerate(csv.DictReader(file), start=2):
            source = (row.get("source") or "").strip().lower()
            token = (row.get("token") or "").strip()
            if source not in sources or not token:
                log.warning("companies line %d skipped: need a known source and a token, got %r", line_number, row)
                continue
            if (source, token) in seen:
                log.warning("companies line %d skipped: %s/%s is listed twice", line_number, source, token)
                continue
            seen.add((source, token))
            name = (row.get("name") or "").strip() or token
            companies.append(Company(source, token, name, (row.get("industry") or "").strip()))
    return companies


def collect(companies, adapters=ADAPTERS):
    """Run every company through its adapter and gather the postings."""
    report = CollectionReport()
    for company in companies:
        label = f"{company.source}/{company.token}"
        try:
            postings = adapters[company.source](company)
        except Exception as error:  # any failure is this company's alone; keep going
            log.warning("%s failed: %s", label, error)
            report.failed[label] = str(error) or type(error).__name__
            continue
        report.counts[label] = len(postings)
        report.postings.extend(postings)
        log.info("%s: %d postings", label, len(postings))
    return report


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    companies = load_companies(argv[0] if argv else DEFAULT_COMPANIES)
    report = collect(companies)
    print("\n" + report.summary())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
