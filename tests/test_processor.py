from datetime import datetime, timezone

from jobmatcher.postings import RawPosting
from jobmatcher.processor import process, process_one

REQUIREMENTS = "<p><strong>Requirements</strong></p><ul><li>Experience with SQL and Python</li><li>Bachelor's degree preferred</li></ul>"


def raw(**overrides):
    fields = dict(
        source="greenhouse",
        source_id="1",
        title="Junior Data Analyst",
        company="Acme",
        url="https://example.com/1",
        description_html=REQUIREMENTS,
        locations=["Chicago, IL"],
    )
    fields.update(overrides)
    return RawPosting(**fields)


def test_a_good_posting_becomes_a_processed_job():
    job, reason = process_one(raw())
    assert reason is None
    assert job.us_status == "us"
    assert job.states == ["IL"]
    assert job.remote is False
    assert job.level == "entry"
    assert job.education == "preferred"  # from the degree line...
    assert job.requirement_lines == ["Experience with SQL and Python"]  # ...which isn't scored
    assert job.extraction == "heading"


def test_education_and_availability_lines_are_not_scored():
    html = ("<p><strong>Requirements</strong></p><ul>"
            "<li>Currently pursuing a degree in statistics or economics</li>"
            "<li>Available during Summer 2027 for a 12 week internship</li>"
            "<li>High School Diploma or GED Equivalent</li>"
            "<li>Experience building dashboards in Tableau</li></ul>")
    job, _ = process_one(raw(description_html=html))
    assert job.requirement_lines == ["Experience building dashboards in Tableau"]
    assert job.education == "required"


def test_a_job_with_only_education_lines_is_dropped():
    html = "<p><strong>Requirements</strong></p><ul><li>Bachelor's degree in any field</li></ul>"
    assert process_one(raw(description_html=html)) == (None, "no_requirement_lines")


def test_lines_from_the_source_are_used_first():
    job, _ = process_one(raw(source="lever", requirement_lines=["Experience with Tableau dashboards"]))
    assert job.requirement_lines == ["Experience with Tableau dashboards"]
    assert job.extraction == "source"


def test_jobs_outside_the_us_are_dropped():
    assert process_one(raw(locations=["London, UK"])) == (None, "outside_us")


def test_unknown_location_is_kept():
    job, _ = process_one(raw(locations=["Hybrid"]))
    assert job.us_status == "unknown"


def test_senior_jobs_are_dropped():
    assert process_one(raw(title="Senior Data Analyst")) == (None, "not_entry_level")


def test_jobs_without_requirement_lines_are_dropped():
    assert process_one(raw(description_html="<p>Hi</p>")) == (None, "no_requirement_lines")


def test_report_counts_every_reason_and_removes_duplicates():
    old = datetime(2026, 10, 1, tzinfo=timezone.utc)
    new = datetime(2026, 11, 1, tzinfo=timezone.utc)
    postings = [
        raw(source_id="1", posted_at=old),
        raw(source_id="1", posted_at=old),  # same ID twice
        raw(source_id="2", posted_at=new),  # same job re-posted under a new ID
        raw(source_id="3", locations=["Toronto, Canada"]),
        raw(source_id="4", title="Staff Engineer"),
    ]
    report = process(postings)
    assert [job.source_id for job in report.jobs] == ["2"]  # the newest copy wins
    assert report.dropped == {"duplicate_id": 1, "repost": 1, "outside_us": 1, "not_entry_level": 1}
    assert report.summary().startswith("1 jobs kept; dropped:")
