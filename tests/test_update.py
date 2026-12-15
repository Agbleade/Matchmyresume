from datetime import datetime, timedelta, timezone

from jobmatcher import update
from jobmatcher.collector import Company
from jobmatcher.postings import RawPosting
from jobmatcher.store import JobStore
from jobmatcher.sources.http import SourceError
from tests.fake_embedder import FakeEmbedder
from tests.mocks import MockJobSource

NOW = datetime(2026, 11, 15, 6, 0, tzinfo=timezone.utc)
HTML = "<p><strong>Requirements</strong></p><ul><li>Experience with SQL and Python</li></ul>"


def raw(source_id, title="Junior Data Analyst", locations=("Chicago, IL",)):
    return RawPosting(source="greenhouse", source_id=source_id, title=title, company="Acme",
                      url=f"https://example.com/{source_id}", description_html=HTML, locations=list(locations))


def test_given_postings_flow_into_the_store(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    postings = [raw("1"), raw("2", title="Senior Data Analyst"), raw("3", locations=["London, UK"])]
    report = update.run(store, FakeEmbedder(), postings=postings, now=NOW)
    assert report.total_jobs == 1
    assert "not_entry_level 1" in report.processed and "outside_us 1" in report.processed
    assert report.new_lines == 1


def test_a_stored_job_the_rules_now_reject_is_removed_at_once(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    update.run(store, FakeEmbedder(), postings=[raw("1"), raw("2", title="Junior Analyst II")], now=NOW)
    assert store.count_jobs() == 2
    # Next day job 2 is still on its board but now reads as senior: it goes now, not in 3 days.
    report = update.run(store, FakeEmbedder(), postings=[raw("1"), raw("2", title="Senior Analyst")],
                        now=NOW + timedelta(days=1))
    assert store.count_jobs() == 1
    assert report.removed == 1


def test_jobs_from_a_failed_company_survive_until_the_clean_up(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    companies = [Company("greenhouse", "up", "Up"), Company("greenhouse", "down", "Down")]

    def one_job(company):  # a different title per company, or the Processor sees a repost
        return [raw(f"{company.token}-1", title=f"Junior Analyst at {company.name}")]

    def adapter_all_up(company):
        return one_job(company)

    def adapter_down_fails(company):
        if company.token == "down":
            raise SourceError("HTTP 503 after 4 attempts", 503)
        return one_job(company)

    update.run(store, FakeEmbedder(), companies=companies, now=NOW, sources=[MockJobSource("greenhouse", adapter_all_up)])
    assert store.count_jobs() == 2

    report = update.run(store, FakeEmbedder(), companies=companies, now=NOW + timedelta(days=1),
                        sources=[MockJobSource("greenhouse", adapter_down_fails)])
    assert "1 failed" in report.collected
    assert store.count_jobs() == 2  # Down's job keeps yesterday's copy

    update.run(store, FakeEmbedder(), companies=companies, now=NOW + timedelta(days=4),
               sources=[MockJobSource("greenhouse", adapter_down_fails)])  # Down is still failing
    assert store.count_jobs() == 1  # not seen for 3+ days: removed
