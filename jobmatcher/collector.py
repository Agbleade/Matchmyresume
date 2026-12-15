"""Job Collector main loop: company list in, RawPostings out.

Reads the company list, hands each company to the JobSource for its board, and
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

from jobmatcher.interfaces import JobSource
from jobmatcher.postings import RawPosting
from jobmatcher.sources.greenhouse import GreenhouseSource
from jobmatcher.sources.lever import LeverSource

log = logging.getLogger(__name__)

DEFAULT_COMPANIES = Path(__file__).resolve().parent.parent / "data" / "companies.csv"

# The sources used when none are passed in. Adding a source (say Ashby) means
# writing an AshbySource(JobSource) class and listing it; collect() never changes.
DEFAULT_SOURCES: tuple[JobSource, ...] = (GreenhouseSource(), LeverSource())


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


def load_companies(path=DEFAULT_COMPANIES, sources=DEFAULT_SOURCES):
    """Read the company list. Bad or repeated rows are logged and skipped, never fatal."""
    known = {source.name for source in sources}
    companies, seen = [], set()
    with open(path, newline="", encoding="utf-8") as file:
        for line_number, row in enumerate(csv.DictReader(file), start=2):
            source = (row.get("source") or "").strip().lower()
            token = (row.get("token") or "").strip()
            if source not in known or not token:
                log.warning("companies line %d skipped: need a known source and a token, got %r", line_number, row)
                continue
            if (source, token) in seen:
                log.warning("companies line %d skipped: %s/%s is listed twice", line_number, source, token)
                continue
            seen.add((source, token))
            name = (row.get("name") or "").strip() or token
            companies.append(Company(source, token, name, (row.get("industry") or "").strip()))
    return companies


def collect(companies, sources=DEFAULT_SOURCES):
    """Run every company through its source and gather the postings.

    Works with any JobSource subclass: it only calls source.fetch(company).
    """
    by_name = {source.name: source for source in sources}
    report = CollectionReport()
    for company in companies:
        label = f"{company.source}/{company.token}"
        try:
            postings = by_name[company.source].fetch(company)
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
