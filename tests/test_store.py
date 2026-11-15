from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from jobmatcher.processor import ProcessedJob
from jobmatcher.store import JobStore
from tests.fake_embedder import FakeEmbedder

NOW = datetime(2026, 11, 15, 6, 0, tzinfo=timezone.utc)


def job(source_id="1", lines=("Experience with SQL", "Bachelor's degree preferred"), **overrides):
    fields = dict(
        source="greenhouse", source_id=source_id, title="Junior Data Analyst", company="Acme",
        url=f"https://example.com/{source_id}", locations=["Chicago, IL"], us_status="us",
        states=["IL"], remote=False, level="entry", internship=False, min_years=1,
        education="preferred", requirement_lines=list(lines), extraction="heading",
        posted_at=NOW - timedelta(days=5),
    )
    fields.update(overrides)
    return ProcessedJob(**fields)


@pytest.fixture
def store(tmp_path):
    s = JobStore(tmp_path / "jobs.db")
    yield s
    s.close()


def test_saved_jobs_come_back_for_matching(store):
    embedder = FakeEmbedder()
    store.save_jobs([job()], embedder, now=NOW)
    jobs, vectors = store.load_for_matching()

    assert len(jobs) == 1
    loaded = jobs[0]
    assert loaded["title"] == "Junior Data Analyst"
    assert loaded["states"] == ["IL"] and loaded["remote"] is False
    assert loaded["lines"] == ["Experience with SQL", "Bachelor's degree preferred"]
    assert vectors.shape == (2, 384)
    expected = embedder.encode(["Experience with SQL"])[0]
    assert np.allclose(vectors[loaded["line_rows"][0]], expected)
    assert store.last_collected() == NOW


def test_each_unique_line_is_embedded_once(store):
    embedder = FakeEmbedder()
    shared = ("Experience with SQL", "Strong communication skills")
    assert store.save_jobs([job("1", shared), job("2", shared)], embedder, now=NOW) == 2
    assert store.save_jobs([job("3", shared + ("Familiarity with Tableau",))], embedder, now=NOW) == 1
    assert embedder.calls[-1] == ["Familiarity with Tableau"]


def test_saving_again_updates_instead_of_duplicating(store):
    store.save_jobs([job()], FakeEmbedder(), now=NOW)
    store.save_jobs([job(title="Junior Data Analyst (Remote)", lines=("Experience with Python",))], FakeEmbedder(), now=NOW)
    jobs, _ = store.load_for_matching()
    assert len(jobs) == 1
    assert jobs[0]["title"] == "Junior Data Analyst (Remote)"
    assert jobs[0]["lines"] == ["Experience with Python"]


def test_cleanup_removes_unseen_jobs_and_unused_lines(store):
    embedder = FakeEmbedder()
    store.save_jobs([job("old-seen", lines=("Only on the unseen job",))], embedder, now=NOW - timedelta(days=4))
    store.save_jobs([job("fresh")], embedder, now=NOW)
    assert store.cleanup(now=NOW) == 1
    jobs, vectors = store.load_for_matching()
    assert [j["source_id"] for j in jobs] == ["fresh"]
    assert vectors.shape[0] == 2  # the line only the unseen job used is gone


def test_a_long_open_job_still_on_its_board_is_kept(store):
    store.save_jobs([job("evergreen", posted_at=NOW - timedelta(days=200))], FakeEmbedder(), now=NOW)
    assert store.cleanup(now=NOW) == 0


def test_a_failed_save_changes_nothing(store):
    store.save_jobs([job("1")], FakeEmbedder(), now=NOW)

    class BrokenEmbedder:
        def encode(self, texts):
            raise RuntimeError("model failed to load")

    with pytest.raises(RuntimeError):
        store.save_jobs([job("2", lines=("A brand new requirement line",))], BrokenEmbedder(), now=NOW)
    assert store.count_jobs() == 1


def test_empty_store(store):
    jobs, vectors = store.load_for_matching()
    assert jobs == [] and vectors.shape == (0, 384)
    assert store.last_collected() is None
