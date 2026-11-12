from datetime import datetime, timezone

import pytest

from jobmatcher.sources import lever
from jobmatcher.sources.http import SourceError
from tests.fakes import FakeResponse, FakeSession


def lever_job(**overrides):
    """One posting shaped like Lever's real JSON (taken from Palantir's live board)."""
    job = {
        "id": "6ed76ce8-4156-4b60-b120-403538bd66cd",
        "text": "Junior Data Analyst",
        "categories": {"location": "Denver, CO", "allLocations": ["Denver, CO", "New York, NY"]},
        "workplaceType": "onsite",
        "hostedUrl": "https://jobs.lever.co/acme/6ed76ce8",
        "createdAt": 1786469891368,
        "description": "<div>About Acme</div>",
        "lists": [
            {"text": "Core Responsibilities", "content": "<li>Build dashboards</li>"},
            {"text": "What We Require", "content": "\n<li>Experience with SQL</li>\n<li>Bachelor's degree</li>"},
            {"text": "What We Value", "content": "<li>Familiarity with Tableau</li>"},
            {"text": "To Apply", "content": "<li>Submit a resume</li>"},
        ],
        "additional": "<div>Benefits</div>",
    }
    job.update(overrides)
    return job


def fetch(*jobs, company_name=None):
    session = FakeSession(FakeResponse(200, list(jobs)))
    return lever.fetch_company("acme", company_name=company_name, session=session)


def test_posting_is_converted():
    [posting] = fetch(lever_job(), company_name="Acme Corp")
    assert posting.source == "lever"
    assert posting.source_id == "6ed76ce8-4156-4b60-b120-403538bd66cd"
    assert posting.title == "Junior Data Analyst"
    assert posting.company == "Acme Corp"
    assert posting.locations == ["Denver, CO", "New York, NY"]
    assert posting.url == "https://jobs.lever.co/acme/6ed76ce8"
    assert posting.posted_at == datetime.fromtimestamp(1786469891.368, tz=timezone.utc)


def test_only_requirement_sections_become_requirement_lines():
    [posting] = fetch(lever_job())
    assert posting.requirement_lines == [
        "Experience with SQL",
        "Bachelor's degree",
        "Familiarity with Tableau",
    ]


@pytest.mark.parametrize(
    "heading",
    ["Requirements", "What We Required", "Minimum Qualifications", "What you'll need",
     "What you’ll need", "Technologies We Use", "About You", "Nice to have", "Who You Are"],
)
def test_requirement_headings_seen_in_the_wild_are_recognised(heading):
    [posting] = fetch(lever_job(lists=[{"text": heading, "content": "<li>Python</li>"}]))
    assert posting.requirement_lines == ["Python"]


@pytest.mark.parametrize(
    "heading", ["Core Responsibilities", "What You'll Do", "Where You'll Be", "To Apply", "Our Principles"]
)
def test_non_requirement_headings_are_ignored(heading):
    [posting] = fetch(lever_job(lists=[{"text": heading, "content": "<li>Build</li>"}]))
    assert posting.requirement_lines == []


def test_description_contains_every_section():
    [posting] = fetch(lever_job())
    for text in ["About Acme", "<h3>Core Responsibilities</h3>", "Experience with SQL", "Benefits"]:
        assert text in posting.description_html


@pytest.mark.parametrize(
    "workplace, remote", [("remote", True), ("onsite", False), ("hybrid", False), (None, None)]
)
def test_workplace_type_sets_remote(workplace, remote):
    [posting] = fetch(lever_job(workplaceType=workplace))
    assert posting.remote is remote


def test_company_falls_back_to_site_name():
    [posting] = fetch(lever_job())
    assert posting.company == "acme"


def test_location_falls_back_when_all_locations_missing():
    [posting] = fetch(lever_job(categories={"location": "Remote - US"}))
    assert posting.locations == ["Remote - US"]


def test_empty_intro_with_sections_is_still_a_valid_posting():
    [posting] = fetch(lever_job(description=""))
    assert "Experience with SQL" in posting.description_html
    assert posting.requirement_lines[0] == "Experience with SQL"


def test_posting_with_no_text_anywhere_is_skipped_and_the_rest_kept(caplog):
    empty = lever_job(id="1", description="", lists=[], additional="")
    postings = fetch(empty, lever_job(id="2"))
    assert [p.source_id for p in postings] == ["2"]
    assert "missing description_html" in caplog.text


def test_unknown_site_raises_for_the_collector_to_handle():
    session = FakeSession(FakeResponse(404))
    with pytest.raises(SourceError) as error:
        lever.fetch_company("no-such-company", session=session)
    assert error.value.status == 404


def test_unexpected_answer_shape_raises():
    session = FakeSession(FakeResponse(200, {"ok": False}))
    with pytest.raises(SourceError, match="expected a list"):
        lever.fetch_company("acme", session=session)


def test_missing_or_odd_dates_become_none():
    postings = fetch(lever_job(id="1", createdAt=None), lever_job(id="2", createdAt="soon"))
    assert [p.posted_at for p in postings] == [None, None]
