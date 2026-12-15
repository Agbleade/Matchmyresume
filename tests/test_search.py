from datetime import datetime, timezone

import pytest

from jobmatcher.pdfmaker import make_pdf
from jobmatcher.processor import ProcessedJob
from jobmatcher.resume import ResumeError
from jobmatcher.search import NoJobsError
from jobmatcher.store import JobStore
from jobmatcher.wiring import build_search_service
from tests.fake_embedder import FakeEmbedder

RESUME = make_pdf([
    "Jordan Rivera", "jordan@example.com", "EXPERIENCE",
    "- Wrote SQL queries in PostgreSQL to speed up weekly reports for the finance team",
    "- Built Tableau dashboards that the sales team used every single morning",
    "- Automated a monthly report with Python and pandas, saving four hours each month",
    "- Presented findings to managers and wrote clear summaries of every analysis we ran",
])


def job(source_id, lines, states=("IL",)):
    return ProcessedJob(
        source="greenhouse", source_id=source_id, title=f"Analyst {source_id}", company="Acme",
        url=f"https://example.com/{source_id}", locations=["Chicago, IL"], us_status="us",
        states=list(states), remote=False, level="entry", internship=False, min_years=None,
        education=None, requirement_lines=list(lines), extraction="heading",
        posted_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def service(tmp_path):
    service = build_search_service(tmp_path / "jobs.db", embedder=FakeEmbedder())
    service.store_path = tmp_path / "jobs.db"  # for fill() below
    return service


def fill(service, jobs):
    store = JobStore(service.store_path)
    store.save_jobs(jobs, service.embedder)
    store.close()


def test_search_end_to_end(service):
    fill(service, [
        job("fit", ["Wrote SQL queries in PostgreSQL to speed up weekly reports for the finance team",
                    "Built Tableau dashboards that the sales team used every single morning",
                    "Experience operating a forklift in a warehouse"]),
        job("far", ["Licensed to drive a commercial truck", "Experience operating a forklift"], states=("TX",)),
    ])
    result = service.search(RESUME)
    assert [m.job["source_id"] for m in result.matches] == ["fit"]
    assert result.matches[0].covered == 2
    assert not any("example.com" in line for line in result.resume_lines)
    assert result.jobs_searched == 2


def test_location_filter_is_applied(service):
    fill(service, [job("il", ["Wrote SQL queries in PostgreSQL to speed up weekly reports for the finance team"])])
    assert service.search(RESUME, state="TX").matches == []
    assert service.search(RESUME, state="TX").jobs_searched == 0


def test_bad_resume_is_reported_before_any_matching(service):
    with pytest.raises(ResumeError):
        service.search(b"not a pdf")


def test_warm_up_loads_the_model_and_jobs(service):
    fill(service, [job("a", ["Wrote SQL queries in PostgreSQL to speed up weekly reports for the finance team"])])
    service.warm_up()
    assert service.embedder.calls[-1] == ["warm up"]
    assert len(service._jobs) == 1


def test_empty_store(service):
    with pytest.raises(NoJobsError):
        service.search(RESUME)
    count, collected, stale = service.status()
    assert (count, collected, stale) == (0, None, True)
