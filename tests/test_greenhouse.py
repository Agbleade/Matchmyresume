from datetime import datetime, timedelta, timezone

import pytest

from jobmatcher.sources import greenhouse
from jobmatcher.sources.http import SourceError
from tests.fakes import FakeResponse, FakeSession


def gh_job(**overrides):
    """One job shaped like Greenhouse's real JSON (content arrives escaped)."""
    job = {
        "id": 7241193,
        "title": "Junior Data Analyst",
        "company_name": "Acme",
        "absolute_url": "https://boards.greenhouse.io/acme/jobs/7241193",
        "content": "&lt;ul&gt;&lt;li&gt;Experience with SQL&lt;/li&gt;&lt;/ul&gt;",
        "location": {"name": "Chicago, IL"},
        "first_published": "2026-11-10T04:49:33-05:00",
        "updated_at": "2026-11-10T17:52:22-05:00",
    }
    job.update(overrides)
    return job


def test_job_is_converted_and_description_unescaped():
    session = FakeSession(FakeResponse(200, {"jobs": [gh_job()]}))
    [posting] = greenhouse.fetch_company("acme", session=session)

    assert posting.source == "greenhouse"
    assert posting.source_id == "7241193"
    assert posting.company == "Acme"
    assert posting.locations == ["Chicago, IL"]
    assert posting.description_html == "<ul><li>Experience with SQL</li></ul>"
    assert posting.posted_at == datetime(2026, 11, 10, 4, 49, 33, tzinfo=timezone(timedelta(hours=-5)))


def test_asks_for_full_content_of_the_right_board():
    session = FakeSession(FakeResponse(200, {"jobs": []}))
    greenhouse.fetch_company("acme", session=session)
    url, params = session.calls[0]
    assert url == "https://boards-api.greenhouse.io/v1/boards/acme/jobs"
    assert params == {"content": "true"}


def test_invalid_job_is_skipped_and_the_rest_kept(caplog):
    jobs = [gh_job(id=1, content=""), gh_job(id=2)]
    session = FakeSession(FakeResponse(200, {"jobs": jobs}))
    postings = greenhouse.fetch_company("acme", session=session)

    assert [p.source_id for p in postings] == ["2"]
    assert "missing description_html" in caplog.text


def test_unknown_board_raises_for_the_collector_to_handle():
    session = FakeSession(FakeResponse(404))
    with pytest.raises(SourceError) as error:
        greenhouse.fetch_company("no-such-company", session=session)
    assert error.value.status == 404


def test_unexpected_answer_shape_raises():
    session = FakeSession(FakeResponse(200, ["not", "an", "object"]))
    with pytest.raises(SourceError, match="expected an object"):
        greenhouse.fetch_company("acme", session=session)


def test_missing_company_name_falls_back_to_board_token():
    session = FakeSession(FakeResponse(200, {"jobs": [gh_job(company_name=None)]}))
    [posting] = greenhouse.fetch_company("acme", session=session)
    assert posting.company == "acme"


def test_missing_or_odd_dates_become_none():
    jobs = [gh_job(id=1, first_published=None, updated_at=None), gh_job(id=2, first_published="soon")]
    session = FakeSession(FakeResponse(200, {"jobs": jobs}))
    assert [p.posted_at for p in greenhouse.fetch_company("acme", session=session)] == [None, None]
