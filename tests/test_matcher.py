"""The Matcher, checked against the worked examples from the design (Jobs A, B, E, F)."""

import numpy as np
import pytest

from jobmatcher.matcher import label_for, match, passes_location

DIM = 8


def unit(i):
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = 1.0
    return v


def toward(i, similarity):
    """A unit vector whose cosine similarity with unit(i) is exactly `similarity`."""
    v = np.zeros(DIM, dtype=np.float32)
    v[i] = similarity
    v[DIM - 1] = np.sqrt(1 - similarity ** 2)
    return v


def build(job_specs, resume_size=4):
    """job_specs: {name: [similarity of each requirement to resume line 0..]} -> jobs, job vectors, resume."""
    resume_lines = [f"resume line {i}" for i in range(resume_size)]
    resume_vectors = np.stack([unit(i) for i in range(resume_size)])
    jobs, rows = [], []
    for name, sims in job_specs.items():
        line_rows = []
        for k, sim in enumerate(sims):
            line_rows.append(len(rows))
            rows.append(toward(k % resume_size, sim) if sim > 0 else unit(DIM - 2))
        jobs.append({
            "title": name, "company": name, "line_rows": line_rows, "lines": [f"{name} requirement {k}" for k in range(len(sims))],
            "us_status": "us", "remote": False, "states": ["IL"],
        })
    return resume_lines, resume_vectors, jobs, np.stack(rows)


def titles(matches):
    return [m.job["title"] for m in matches]


def test_job_b_beats_job_a():
    # A: 2 requirements, both just covered (100%) -> capped to Partial.
    # B: 4 requirements, 3 strongly covered (75%) -> Strong.
    resume_lines, resume_vectors, jobs, vectors = build({"A": [0.55, 0.55], "B": [0.9, 0.9, 0.9, 0.0]})
    matches = match(resume_lines, resume_vectors, jobs, vectors)
    assert titles(matches) == ["B", "A"]
    assert [m.label for m in matches] == ["Strong", "Partial"]
    assert (matches[0].covered, matches[0].total) == (3, 4)


def test_job_e_beats_job_f():
    # E: 5 requirements, 3 covered (60%) -> Strong. F: 2 of 2 (100%) -> capped to Partial.
    resume_lines, resume_vectors, jobs, vectors = build({"F": [0.8, 0.8], "E": [0.8, 0.8, 0.8, 0.0, 0.0]})
    assert titles(match(resume_lines, resume_vectors, jobs, vectors)) == ["E", "F"]


def test_ties_are_broken_by_average_similarity():
    # C and D both 3 of 4 (75%, Strong); C's matches are far more convincing.
    resume_lines, resume_vectors, jobs, vectors = build({"D": [0.58, 0.58, 0.58, 0.0], "C": [0.85, 0.85, 0.85, 0.0]})
    assert titles(match(resume_lines, resume_vectors, jobs, vectors)) == ["C", "D"]


def test_zero_percent_is_hidden_and_explanations_are_given():
    resume_lines, resume_vectors, jobs, vectors = build({"None": [0.1, 0.2, 0.3], "Some": [0.9, 0.2, 0.3]})
    [only] = match(resume_lines, resume_vectors, jobs, vectors)
    assert only.job["title"] == "Some"
    assert only.label == "Low"
    assert only.covered_lines[0][:2] == ("Some requirement 0", "resume line 0")
    assert only.missing_lines == ["Some requirement 1", "Some requirement 2"]


@pytest.mark.parametrize(
    "covered, total, label",
    [(3, 4, "Strong"), (3, 5, "Strong"), (2, 2, "Partial"), (2, 4, "Partial"), (2, 5, "Partial"),
     (1, 4, "Low"), (0, 4, None)],
)
def test_labels(covered, total, label):
    assert label_for(covered, total) == label


def test_location_filter():
    in_il = {"us_status": "us", "remote": False, "states": ["IL"]}
    remote = {"us_status": "us", "remote": True, "states": []}
    unknown = {"us_status": "unknown", "remote": True, "states": []}
    assert passes_location(in_il, "IL") and not passes_location(in_il, "MO")
    assert passes_location(remote, "MO")
    assert not passes_location(unknown, "MO")
    assert all(passes_location(job, None) for job in (in_il, remote, unknown))


def test_top_n_limits_results():
    resume_lines, resume_vectors, jobs, vectors = build({f"J{i}": [0.9, 0.9, 0.9] for i in range(30)})
    for job in jobs:
        job["company"] = job["title"]  # 30 different companies, so nothing is grouped
    assert len(match(resume_lines, resume_vectors, jobs, vectors, top_n=20)) == 20


def test_the_same_job_in_many_places_is_shown_once():
    resume_lines, resume_vectors, jobs, vectors = build({"Key Holder, Oakland": [0.9, 0.9, 0.9],
                                                         "Analyst": [0.8, 0.8, 0.8]})
    store_copy = dict(jobs[0], title="Key Holder, San Bruno")  # same company, same requirement lines
    jobs.append(store_copy)
    for job in jobs:
        job["company"] = "Gopuff" if "Key Holder" in job["title"] else "Acme"
    matches = match(resume_lines, resume_vectors, jobs, vectors)
    assert titles(matches) == ["Key Holder, Oakland", "Analyst"]
    assert [j["title"] for j in matches[0].other_postings] == ["Key Holder, San Bruno"]
