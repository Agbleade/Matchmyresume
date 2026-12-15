"""Greenhouse adapter: one company's public job board -> RawPostings.

API: GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
No key is needed: "Job Board data is publicly available, so authentication is
not required for any GET endpoints." (Greenhouse Job Board API docs)
"""

import html
import logging
from datetime import datetime

from jobmatcher.interfaces import JobSource
from jobmatcher.postings import InvalidPosting, RawPosting
from jobmatcher.sources.http import SourceError, get_json

log = logging.getLogger(__name__)

API_URL = "https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"


class GreenhouseSource(JobSource):
    """JobSource for companies whose careers page runs on Greenhouse."""

    name = "greenhouse"

    def __init__(self, session=None, sleep=None):
        self.session, self.sleep = session, sleep  # injectable, so tests never touch the internet

    def fetch(self, company):
        return fetch_company(company.token, session=self.session, sleep=self.sleep)


def fetch_company(board_token, session=None, sleep=None):
    """Return the valid postings on one company's Greenhouse board.

    Raises SourceError if the board can't be read (wrong token, Greenhouse
    down); the Collector records that company as failed and carries on.
    """
    kwargs = {"session": session}
    if sleep is not None:
        kwargs["sleep"] = sleep
    data = get_json(API_URL.format(board_token=board_token), params={"content": "true"}, **kwargs)
    if not isinstance(data, dict):
        raise SourceError(f"Greenhouse board {board_token!r}: expected an object, got {type(data).__name__}")

    postings = []
    for job in data.get("jobs", []):
        try:
            postings.append(to_posting(job, board_token))
        except InvalidPosting as problem:
            log.warning("Greenhouse job %s at %r skipped: %s", job.get("id"), board_token, problem)
    return postings


def to_posting(job, board_token):
    """Convert one job from Greenhouse's JSON into a RawPosting."""
    location = (job.get("location") or {}).get("name", "")
    return RawPosting(
        source="greenhouse",
        source_id=str(job.get("id") or ""),
        title=job.get("title") or "",
        company=job.get("company_name") or board_token,
        url=job.get("absolute_url") or "",
        # Greenhouse sends the description escaped ("&lt;li&gt;"), so turn it
        # back into real HTML or the Processor would never find any bullets.
        description_html=html.unescape(job.get("content") or ""),
        locations=[location],
        posted_at=parse_time(job.get("first_published") or job.get("updated_at")),
    )


def parse_time(value):
    """Greenhouse times look like '2026-11-10T04:49:33-05:00'; None if missing or odd."""
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
