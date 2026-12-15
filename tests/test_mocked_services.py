"""Project 2: testing through the interfaces with mocks.

The AI model (MiniLM), the SQLite database, the PDF library and the job board
APIs are all replaced by the mocks in tests/mocks.py, or by unittest.mock
objects built from the interface (spec=...). No test here loads a model,
opens a database file or touches the internet.
"""

from datetime import timedelta
from unittest.mock import Mock

import numpy as np
import pytest

from jobmatcher import update
from jobmatcher.collector import Company, collect, load_companies
from jobmatcher.embedder import DIMENSIONS, SentenceTransformerEmbedder
from jobmatcher.interfaces import EmbeddingModel, JobReader, JobSource, JobWriter, ResumeReader
from jobmatcher.postings import RawPosting
from jobmatcher.resume import PdfResumeReader, ResumeError
from jobmatcher.search import NoJobsError, SearchService
from jobmatcher.sources.greenhouse import GreenhouseSource
from jobmatcher.sources.http import SourceError
from jobmatcher.sources.lever import LeverSource
from jobmatcher.store import JobStore
from tests.fakes import FakeResponse, FakeSession
from tests.mocks import NOW, InMemoryJobStore, MockEmbeddingModel, MockJobSource, MockResumeReader, ModelUnavailable

RESUME_LINES = ["Wrote SQL queries for weekly reports", "Built dashboards in Tableau", "Python scripting"]


def make_service(jobs, resume_lines=RESUME_LINES, model=None, collected=NOW):
    model = model or MockEmbeddingModel()
    store = InMemoryJobStore(model, jobs, collected=collected)
    service = SearchService(open_jobs=lambda: store, embedder=model, resume_reader=MockResumeReader(resume_lines))
    return service, store, model


# --- The mocked AI service (MockEmbeddingModel) -----------------------------

def test_mock_model_returns_fake_vectors_of_the_real_shape():
    vectors = MockEmbeddingModel().encode(["a", "b", "c"])
    assert vectors.shape == (3, DIMENSIONS) and vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)  # unit length, like the real model


def test_mock_model_is_deterministic_and_aliases_fake_similarity():
    model = MockEmbeddingModel(aliases={"SQL": "Databases"})
    same, other, alias = model.encode(["Databases", "Cooking", "SQL"]) @ model.encode(["Databases"]).T
    assert same[0] == pytest.approx(1.0)
    assert abs(other[0]) < 0.3
    assert alias[0] == pytest.approx(1.0)  # "SQL" is treated as meaning "Databases"


def test_search_uses_the_injected_model_not_the_real_one():
    service, _, model = make_service([{"id": "fit", "lines": RESUME_LINES[:2]}])
    service.search(b"%PDF fake")
    assert model.calls[-1] == RESUME_LINES  # the resume lines went to the mock, not to MiniLM


def test_search_end_to_end_with_mocks_ranks_the_best_job_first():
    service, _, _ = make_service([
        {"id": "weak", "lines": [RESUME_LINES[0], "Forklift licence", "Ten years of nursing"]},
        {"id": "fit", "lines": RESUME_LINES[:2] + ["Forklift licence"]},
    ])
    result = service.search(b"%PDF fake")
    assert [m.job["source_id"] for m in result.matches] == ["fit", "weak"]
    assert result.matches[0].label == "Strong" and result.matches[0].covered == 2


def test_aliased_lines_count_as_covered():
    model = MockEmbeddingModel(aliases={"Experience with databases": RESUME_LINES[0]})
    service, _, _ = make_service([{"id": "db", "lines": ["Experience with databases"]}], model=model)
    match = service.search(b"%PDF fake").matches[0]
    assert match.covered_lines[0][1] == RESUME_LINES[0]


def test_a_model_outage_reaches_the_caller():
    model = MockEmbeddingModel()
    service, _, _ = make_service([{"id": "x", "lines": ["Python scripting"]}], model=model)
    model.fail = True
    with pytest.raises(ModelUnavailable):
        service.search(b"%PDF fake")


def test_unittest_mock_built_from_the_interface_also_works():
    fake_model = Mock(spec=EmbeddingModel)
    fake_model.encode.return_value = np.eye(DIMENSIONS, dtype=np.float32)[:1]  # one fake vector
    store = InMemoryJobStore(MockEmbeddingModel(), [{"id": "x", "lines": ["anything"]}])
    service = SearchService(lambda: store, fake_model, MockResumeReader(["one line"]))
    service.search(b"%PDF fake")
    fake_model.encode.assert_called_once_with(["one line"])


# --- The mocked database (InMemoryJobStore) ---------------------------------

def test_an_empty_store_raises_no_jobs_error():
    service, _, _ = make_service([], collected=None)
    with pytest.raises(NoJobsError):
        service.search(b"%PDF fake")


def test_status_reports_count_and_staleness():
    service, _, _ = make_service([{"id": "a", "lines": ["x"]}], collected=NOW - timedelta(days=2))
    count, collected, stale = service.status()
    assert (count, collected, stale) == (1, NOW - timedelta(days=2), True)


def test_jobs_are_loaded_once_and_the_store_is_always_closed():
    service, store, _ = make_service([{"id": "a", "lines": RESUME_LINES[:1]}])
    service.search(b"%PDF fake")
    service.search(b"%PDF fake")
    assert store.loads == 1  # cached in memory between searches
    assert store.closed == 2


def test_jobs_reload_when_a_newer_collection_appears():
    service, store, _ = make_service([{"id": "a", "lines": RESUME_LINES[:1]}])
    service.search(b"%PDF fake")
    store.collected = NOW + timedelta(days=1)  # the daily update ran
    service.search(b"%PDF fake")
    assert store.loads == 2


def test_location_filter_works_with_the_mock_store():
    service, _, _ = make_service([
        {"id": "il", "lines": RESUME_LINES[:1], "states": ["IL"]},
        {"id": "remote", "lines": RESUME_LINES[:1], "states": [], "remote": True},
    ])
    result = service.search(b"%PDF fake", state="TX")
    assert [m.job["source_id"] for m in result.matches] == ["remote"]
    assert result.jobs_searched == 1


def test_update_run_accepts_a_mocked_writer_and_model():
    writer = Mock(spec=JobWriter)
    writer.save_jobs.return_value = 3
    writer.remove_jobs.return_value = 0
    writer.cleanup.return_value = 1
    writer.count_jobs.return_value = 7
    html = "<p><strong>Requirements</strong></p><ul><li>Experience with SQL and Python</li></ul>"
    posting = RawPosting(source="greenhouse", source_id="1", title="Junior Analyst", company="Acme",
                         url="https://example.com/1", description_html=html, locations=["Chicago, IL"])
    report = update.run(writer, MockEmbeddingModel(), postings=[posting], now=NOW)
    writer.save_jobs.assert_called_once()
    assert (report.new_lines, report.removed, report.total_jobs) == (3, 1, 7)


# --- The mocked resume reader ------------------------------------------------

def test_the_resume_reader_gets_the_uploaded_bytes():
    service, _, _ = make_service([{"id": "a", "lines": RESUME_LINES[:1]}])
    service.search(b"%PDF my resume")
    assert service.resume_reader.received == [b"%PDF my resume"]


def test_a_bad_resume_stops_the_search_before_the_model_runs():
    reader = Mock(spec=ResumeReader)
    reader.read.side_effect = ResumeError("not_pdf", "Please upload a PDF.")
    model = MockEmbeddingModel()
    store = InMemoryJobStore(model, [{"id": "a", "lines": ["x"]}])
    calls_before = len(model.calls)
    with pytest.raises(ResumeError):
        SearchService(lambda: store, model, reader).search(b"not a pdf")
    assert len(model.calls) == calls_before


# --- Mocked job board APIs (MockJobSource) and Open/Closed ------------------

def raw(company, n):
    return RawPosting(source=company.source, source_id=f"{company.token}-{n}", title="Junior Analyst",
                      company=company.name, url=f"https://example.com/{n}", description_html="<p>x</p>")


def test_a_new_source_plugs_in_without_changing_collect(tmp_path):
    ashby = MockJobSource("ashby", lambda c: [raw(c, 1)])  # a board the code has never heard of
    path = tmp_path / "companies.csv"
    path.write_text("source,token,name\nashby,notion,Notion\n", encoding="utf-8")
    companies = load_companies(path, sources=[ashby])
    report = collect(companies, [ashby])
    assert [p.source_id for p in report.postings] == ["notion-1"]
    assert ashby.asked == ["notion"]


def test_a_company_with_no_matching_source_is_recorded_as_failed():
    report = collect([Company("workday", "acme", "Acme")], [MockJobSource("lever", lambda c: [])])
    assert "workday/acme" in report.failed


def test_a_source_outage_does_not_stop_the_other_sources():
    def down(company):
        raise SourceError("HTTP 503 after 4 attempts", 503)

    sources = [MockJobSource("greenhouse", down), MockJobSource("lever", lambda c: [raw(c, 1)])]
    report = collect([Company("greenhouse", "a", "A"), Company("lever", "b", "B")], sources)
    assert list(report.failed) == ["greenhouse/a"] and len(report.postings) == 1


def test_greenhouse_source_uses_its_injected_session():
    session = FakeSession(FakeResponse(200, {"jobs": []}))
    postings = GreenhouseSource(session=session, sleep=lambda s: None).fetch(Company("greenhouse", "acme", "Acme"))
    assert postings == []
    assert "boards/acme/jobs" in session.calls[0][0]


def test_lever_source_uses_its_injected_session():
    session = FakeSession(FakeResponse(200, []))
    postings = LeverSource(session=session, sleep=lambda s: None).fetch(Company("lever", "ro", "Ro"))
    assert postings == []
    assert session.calls[0][0].endswith("/postings/ro")


# --- Liskov: every real class can stand in for its interface ----------------

@pytest.mark.parametrize("cls, interface", [
    (SentenceTransformerEmbedder, EmbeddingModel),
    (MockEmbeddingModel, EmbeddingModel),
    (JobStore, JobReader),
    (JobStore, JobWriter),
    (InMemoryJobStore, JobReader),
    (PdfResumeReader, ResumeReader),
    (GreenhouseSource, JobSource),
    (LeverSource, JobSource),
    (MockJobSource, JobSource),
])
def test_implementations_are_subtypes_of_their_interface(cls, interface):
    assert issubclass(cls, interface)


def test_the_real_sqlite_store_and_the_mock_store_give_the_same_matches(tmp_path):
    from jobmatcher.processor import ProcessedJob

    model = MockEmbeddingModel()
    lines = RESUME_LINES[:2] + ["Forklift licence"]
    sqlite = JobStore(tmp_path / "jobs.db")
    sqlite.save_jobs([ProcessedJob(
        source="greenhouse", source_id="fit", title="Job fit", company="Acme", url="https://example.com/fit",
        locations=["Chicago, IL"], us_status="us", states=["IL"], remote=False, level="entry", internship=False,
        min_years=None, education=None, requirement_lines=lines, extraction="heading", posted_at=None,
    )], model, now=NOW)
    sqlite.close()
    reader = MockResumeReader(RESUME_LINES)
    real = SearchService(lambda: JobStore(tmp_path / "jobs.db"), model, reader).search(b"%PDF")
    fake = SearchService(lambda: InMemoryJobStore(model, [{"id": "fit", "lines": lines}], NOW), model, reader).search(b"%PDF")
    assert [(m.covered, m.total, m.label) for m in real.matches] == [(m.covered, m.total, m.label) for m in fake.matches]


def test_interfaces_cannot_be_used_without_implementing_them():
    class Incomplete(EmbeddingModel):
        pass

    with pytest.raises(TypeError):
        Incomplete()
