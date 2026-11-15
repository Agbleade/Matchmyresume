"""Job Processor: RawPostings in, clean ProcessedJobs out (module 2 of the design).

For each posting:
1. Location (location.py): drop jobs that are only outside the US.
2. Requirement lines (text.py): the source's own lines, else extracted from HTML.
   Drop jobs with none, since the Matcher could never score them.
3. Level and education (level.py): drop jobs that aren't entry level. Degree,
   graduation-date and availability lines set the education tag but are left
   out of the lines the Matcher scores (education is a tag, not a score).
Then remove duplicates: the same (source, source_id) twice, or the same title,
company and locations under different IDs (a re-post), keeping the newest.

Every dropped posting is counted by reason, so a sudden jump (say, every job
"outside_us") points straight at what changed.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from jobmatcher.level import classify_education, classify_level, is_scored
from jobmatcher.location import classify
from jobmatcher.postings import RawPosting
from jobmatcher.text import extract_requirement_lines, html_to_text, keep_meaningful, parse


@dataclass
class ProcessedJob:
    source: str
    source_id: str
    title: str
    company: str
    url: str
    locations: list[str]
    us_status: str  # "us" or "unknown" ("non_us" jobs never get this far)
    states: list[str]  # sorted two-letter codes, for the location filter
    remote: bool
    level: str  # "entry" or "not_stated"
    internship: bool
    min_years: Optional[int]  # smallest years of experience asked for, if any
    education: Optional[str]  # "required", "preferred" or None
    requirement_lines: list[str]
    extraction: str  # how the lines were found: "source", "heading", "bullets", "sentences"
    posted_at: Optional[datetime] = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.source, self.source_id)


@dataclass
class ProcessingReport:
    jobs: list[ProcessedJob] = field(default_factory=list)
    dropped: Counter = field(default_factory=Counter)  # reason -> how many

    def summary(self) -> str:
        reasons = ", ".join(f"{reason} {n}" for reason, n in self.dropped.most_common())
        return f"{len(self.jobs)} jobs kept; dropped: {reasons or 'none'}"


def process_one(posting: RawPosting):
    """Return (ProcessedJob, None) if the posting qualifies, else (None, reason)."""
    where = classify(posting.locations, posting.remote)
    if where.us == "non_us":
        return None, "outside_us"

    soup = parse(posting.description_html)
    if posting.requirement_lines:
        lines, extraction = keep_meaningful(posting.requirement_lines), "source"
    else:
        lines, extraction = extract_requirement_lines(soup)
    if not lines:
        return None, "no_requirement_lines"

    level, min_years, internship = classify_level(posting.title, lines, html_to_text(soup))
    if level == "excluded":
        return None, "not_entry_level"

    # Degree, graduation and availability lines feed the education tag but not the score.
    scored_lines = [line for line in lines if is_scored(line)]
    if not scored_lines:
        return None, "no_requirement_lines"

    return ProcessedJob(
        source=posting.source,
        source_id=posting.source_id,
        title=posting.title,
        company=posting.company,
        url=posting.url,
        locations=posting.locations,
        us_status=where.us,
        states=sorted(where.states),
        remote=where.remote,
        level=level,
        internship=internship,
        min_years=min_years,
        education=classify_education(lines),
        requirement_lines=scored_lines,
        extraction=extraction,
        posted_at=posting.posted_at,
    ), None


def process(postings) -> ProcessingReport:
    report = ProcessingReport()
    kept = []
    for posting in postings:
        job, reason = process_one(posting)
        if job is None:
            report.dropped[reason] += 1
        else:
            kept.append(job)
    report.jobs = remove_duplicates(kept, report.dropped)
    return report


def remove_duplicates(jobs, dropped):
    """Keep one job per ID and one per (title, company, locations), preferring the newest."""
    def newest_first(job):
        return job.posted_at.timestamp() if job.posted_at else float("-inf")

    kept, seen_keys, seen_content = [], set(), set()
    for job in sorted(jobs, key=newest_first, reverse=True):
        content = (job.title.lower(), job.company.lower(), tuple(sorted(loc.lower() for loc in job.locations)))
        if job.key in seen_keys:
            dropped["duplicate_id"] += 1
        elif content in seen_content:
            dropped["repost"] += 1
        else:
            kept.append(job)
            seen_content.add(content)
        seen_keys.add(job.key)
    return kept
