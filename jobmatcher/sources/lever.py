"""Lever adapter: one company's public postings -> RawPostings.

API: GET https://api.lever.co/v0/postings/{site}?mode=json
No key is needed to read postings; the API is "designed to help you create a
job site" (Lever postings API docs).

Lever splits each posting into titled sections ("lists"). Only some of them are
requirements: "What We Require" is, "Core Responsibilities" and "To Apply" are
not. So we pick requirement sections by their heading (the shared rule in
jobmatcher/text.py) and pass their bullets on as requirement_lines. If no heading looks like requirements, requirement_lines
stays empty and the Processor extracts lines from the description itself.
"""

import logging
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from jobmatcher.interfaces import JobSource
from jobmatcher.postings import InvalidPosting, RawPosting
from jobmatcher.sources.http import SourceError, get_json
from jobmatcher.text import is_requirement_heading

log = logging.getLogger(__name__)

API_URL = "https://api.lever.co/v0/postings/{site}"

# workplaceType -> remote. Hybrid jobs still need you near an office, so not remote.
REMOTE = {"remote": True, "onsite": False, "hybrid": False}


class LeverSource(JobSource):
    """JobSource for companies whose careers page runs on Lever."""

    name = "lever"

    def __init__(self, session=None, sleep=None):
        self.session, self.sleep = session, sleep

    def fetch(self, company):
        # Lever doesn't send a company name, so pass the one from our company list.
        return fetch_company(company.token, company_name=company.name, session=self.session, sleep=self.sleep)


def fetch_company(site, company_name=None, session=None, sleep=None):
    """Return the valid postings on one company's Lever board.

    `company_name` is the display name from the company list; Lever doesn't send
    one, so without it we fall back to the site name (e.g. "palantir").
    Raises SourceError if the board can't be read; the Collector records that
    company as failed and carries on.
    """
    kwargs = {"session": session}
    if sleep is not None:
        kwargs["sleep"] = sleep
    data = get_json(API_URL.format(site=site), params={"mode": "json"}, **kwargs)
    if not isinstance(data, list):
        raise SourceError(f"Lever site {site!r}: expected a list of postings, got {type(data).__name__}")

    postings = []
    for job in data:
        try:
            postings.append(to_posting(job, company_name or site))
        except InvalidPosting as problem:
            log.warning("Lever posting %s at %r skipped: %s", job.get("id"), site, problem)
    return postings


def to_posting(job, company):
    """Convert one posting from Lever's JSON into a RawPosting."""
    categories = job.get("categories") or {}
    locations = categories.get("allLocations") or [categories.get("location") or ""]
    sections = job.get("lists") or []

    return RawPosting(
        source="lever",
        source_id=str(job.get("id") or ""),
        title=job.get("text") or "",
        company=company,
        url=job.get("hostedUrl") or "",
        description_html=full_description(job, sections),
        locations=locations,
        remote=REMOTE.get((job.get("workplaceType") or "").lower()),
        requirement_lines=requirement_lines(sections),
        posted_at=parse_millis(job.get("createdAt")),
    )


def full_description(job, sections):
    """Lever's `description` is only the intro, so rebuild the whole posting.

    The Processor still reads the full text for the level and education rules
    (e.g. "3+ years", "degree required"), wherever in the posting they appear.
    """
    # Some live postings have an empty intro but full sections, so the intro is
    # optional; only a posting with no text anywhere ends up rejected.
    parts = [job.get("description") or ""]
    for section in sections:
        if (section.get("content") or "").strip():
            parts.append(f"<h3>{(section.get('text') or '').strip()}</h3><ul>{section['content']}</ul>")
    parts.append(job.get("additional") or "")
    return "\n".join(part for part in parts if part.strip())


def requirement_lines(sections):
    """Bullets from the sections whose heading looks like requirements."""
    lines = []
    for section in sections:
        if is_requirement_heading(section.get("text")):
            soup = BeautifulSoup(section.get("content") or "", "html.parser")
            lines.extend(li.get_text(" ", strip=True) for li in soup.find_all("li"))
    return lines


def parse_millis(value):
    """Lever times are milliseconds since 1970 (e.g. 1786469891368); None if missing or odd."""
    try:
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc) if value else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None
