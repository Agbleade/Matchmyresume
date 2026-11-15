"""Matcher (module 5): score every stored job against one resume and rank them.

Scoring is the "middle path" decided on 2026-11-02:
1. A requirement line is covered if its closest resume line has cosine
   similarity >= THRESHOLD.
2. Score = covered / total requirement lines ("you meet 3 of 4").
3. Label: Strong at 60%+ (only if the job has at least 3 requirement lines),
   Partial at 40-59% (or a capped Strong), Low at 1-39%, hidden at 0%.
4. Sort by label, then score, then the average similarity of the covered
   requirements, so short vague postings can't outrank detailed good fits.

Location filter (design, Part 1/8): with a state chosen, a job passes if it's in
that state or is a remote US job. Jobs whose location is "unknown" only show
when the filter is off.

Grouping (added after the first real searches): companies post one job in many
places (Gopuff's "Retail Key Holder" in dozens of towns, each its own posting).
Same company and same requirement lines means the same job, so it's shown once
with its other locations listed, instead of filling the whole top 20.
"""

from dataclasses import dataclass, field

import numpy as np

THRESHOLD = 0.5  # starting value from the design; see the tuning note in the design doc
STRONG_AT = 0.60
PARTIAL_AT = 0.40
MIN_LINES_FOR_STRONG = 3
TOP_N = 5  # Project 1B asks for the top 5 (1A said 20); the app lets the user show up to 20
LABEL_RANK = {"Strong": 3, "Partial": 2, "Low": 1}


@dataclass
class Match:
    job: dict
    covered: int
    total: int
    label: str
    average_similarity: float
    covered_lines: list = field(default_factory=list)  # (requirement, best resume line, similarity)
    missing_lines: list = field(default_factory=list)  # requirements nothing in the resume covers
    other_postings: list = field(default_factory=list)  # the same job posted in other places

    @property
    def score(self) -> float:
        return self.covered / self.total


def passes_location(job, state):
    if not state:
        return True
    if job["us_status"] != "us":
        return False  # can't promise an unknown-location job is in the chosen state
    return job["remote"] or state in job["states"]


def label_for(covered, total):
    score = covered / total
    if score >= STRONG_AT:
        return "Strong" if total >= MIN_LINES_FOR_STRONG else "Partial"
    if score >= PARTIAL_AT:
        return "Partial"
    return "Low" if covered else None


def match(resume_lines, resume_vectors, jobs, job_vectors, state=None, top_n=TOP_N, threshold=THRESHOLD):
    """Return up to `top_n` Matches, best first."""
    candidates = [job for job in jobs if job["line_rows"] and passes_location(job, state)]
    if not candidates or len(resume_lines) == 0:
        return []

    # One matrix product compares every stored requirement line with every resume line.
    similarities = job_vectors @ resume_vectors.T  # (stored lines, resume lines)
    best_resume_line = similarities.argmax(axis=1)
    best_similarity = similarities.max(axis=1)

    matches = []
    for job in candidates:
        rows = job["line_rows"]
        scores = best_similarity[rows]
        is_covered = scores >= threshold
        covered = int(is_covered.sum())
        label = label_for(covered, len(rows))
        if label is None:
            continue  # 0% match: not shown
        covered_lines, missing_lines = [], []
        for text, row, sim, ok in zip(job["lines"], rows, scores, is_covered):
            if ok:
                covered_lines.append((text, resume_lines[best_resume_line[row]], float(sim)))
            else:
                missing_lines.append(text)
        matches.append(Match(
            job=job, covered=covered, total=len(rows), label=label,
            average_similarity=float(scores[is_covered].mean()),
            covered_lines=covered_lines, missing_lines=missing_lines,
        ))

    matches.sort(key=lambda m: (LABEL_RANK[m.label], m.score, m.average_similarity), reverse=True)
    return group_same_job(matches)[:top_n]


def group_same_job(matches):
    """Keep the best-ranked copy of each job; list the other copies under it."""
    groups, ordered = {}, []
    for m in matches:
        key = (m.job["company"].lower(), tuple(m.job["line_rows"]))
        if key in groups:
            groups[key].other_postings.append(m.job)
        else:
            groups[key] = m
            ordered.append(m)
    return ordered
