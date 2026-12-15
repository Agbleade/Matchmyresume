"""Job Store: processed jobs and their requirement-line embeddings in SQLite.

Tables:
- jobs: one row per job, unique by (source, source_id), with first_seen/last_seen.
- lines: one row per unique requirement text, with its embedding (384 float32s
  as bytes). Many jobs repeat the same lines, so each text is embedded once and
  each morning only brand-new lines need the model.
- job_lines: which lines belong to which job, in order.
- meta: small facts such as when jobs were last collected.

Clean-up (design, Part 8): a job not seen on its board for 3 days has probably
been filled, so it is deleted.

The design's second rule, "delete jobs posted more than 60 days ago", was
dropped on 2026-11-15: on the first real run it deleted 1,715 of 2,526 jobs.
Company boards keep many roles open for months (store staff, clinicians,
"always hiring"), and if a job is still on its board it is still open. The
3-day rule already removes closed jobs.
"""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from jobmatcher.embedder import DIMENSIONS
from jobmatcher.interfaces import JobReader, JobWriter

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "jobs.db"
NOT_SEEN_DAYS = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    url TEXT NOT NULL,
    locations TEXT NOT NULL,      -- JSON list
    us_status TEXT NOT NULL,      -- "us" or "unknown"
    states TEXT NOT NULL,         -- JSON list of two-letter codes
    remote INTEGER NOT NULL,
    level TEXT NOT NULL,          -- "entry" or "not_stated"
    internship INTEGER NOT NULL,
    min_years INTEGER,
    education TEXT,               -- "required", "preferred" or NULL
    extraction TEXT NOT NULL,
    posted_at TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    UNIQUE (source, source_id)
);
CREATE TABLE IF NOT EXISTS lines (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL UNIQUE,
    embedding BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS job_lines (
    job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    line_id INTEGER NOT NULL REFERENCES lines(id),
    PRIMARY KEY (job_id, position)
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def utcnow():
    return datetime.now(timezone.utc)


class JobStore(JobReader, JobWriter):
    """SQLite implementation of both storage interfaces."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # ---- writing (the daily update) -------------------------------------------

    def save_jobs(self, jobs, embedder, now=None):
        """Insert or update jobs and mark them seen now. All or nothing: one transaction.

        Only requirement texts not already in `lines` are sent to the embedder.
        Returns how many new lines were embedded.
        """
        now = (now or utcnow()).isoformat()
        with self.db:  # commits on success, rolls back on any error
            new_lines = self._embed_new_lines({line for job in jobs for line in job.requirement_lines}, embedder)
            line_ids = dict(self.db.execute("SELECT text, id FROM lines"))
            for job in jobs:
                job_id = self._upsert_job(job, now)
                self.db.execute("DELETE FROM job_lines WHERE job_id = ?", (job_id,))
                self.db.executemany(
                    "INSERT INTO job_lines (job_id, position, line_id) VALUES (?, ?, ?)",
                    [(job_id, i, line_ids[text]) for i, text in enumerate(job.requirement_lines)],
                )
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('last_collected', ?)", (now,))
        return new_lines

    def _embed_new_lines(self, texts, embedder):
        known = {row[0] for row in self.db.execute("SELECT text FROM lines")}
        new = sorted(texts - known)
        if new:
            vectors = embedder.encode(new)
            self.db.executemany(
                "INSERT INTO lines (text, embedding) VALUES (?, ?)",
                [(text, vector.astype(np.float32).tobytes()) for text, vector in zip(new, vectors)],
            )
        return len(new)

    def _upsert_job(self, job, now):
        values = (
            job.title, job.company, job.url, json.dumps(job.locations), job.us_status,
            json.dumps(job.states), int(job.remote), job.level, int(job.internship), job.min_years,
            job.education, job.extraction, job.posted_at.isoformat() if job.posted_at else None, now,
        )
        self.db.execute(
            """INSERT INTO jobs (title, company, url, locations, us_status, states, remote, level,
                                 internship, min_years, education, extraction, posted_at, last_seen,
                                 source, source_id, first_seen)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (source, source_id) DO UPDATE SET
                 title = excluded.title, company = excluded.company, url = excluded.url,
                 locations = excluded.locations, us_status = excluded.us_status,
                 states = excluded.states, remote = excluded.remote, level = excluded.level,
                 internship = excluded.internship, min_years = excluded.min_years,
                 education = excluded.education, extraction = excluded.extraction,
                 posted_at = excluded.posted_at, last_seen = excluded.last_seen""",
            values + (job.source, job.source_id, now),
        )
        return self.db.execute(
            "SELECT id FROM jobs WHERE source = ? AND source_id = ?", (job.source, job.source_id)
        ).fetchone()[0]

    def remove_jobs(self, keys):
        """Delete these (source, source_id) jobs, e.g. ones the Processor now rejects."""
        with self.db:
            removed = sum(
                self.db.execute("DELETE FROM jobs WHERE source = ? AND source_id = ?", key).rowcount
                for key in keys
            )
            self.db.execute("DELETE FROM lines WHERE id NOT IN (SELECT line_id FROM job_lines)")
        return removed

    def cleanup(self, now=None):
        """Delete jobs not seen for NOT_SEEN_DAYS, then lines no job uses any more."""
        now = now or utcnow()
        unseen_before = (now - timedelta(days=NOT_SEEN_DAYS)).isoformat()
        with self.db:
            removed = self.db.execute("DELETE FROM jobs WHERE last_seen < ?", (unseen_before,)).rowcount
            self.db.execute("DELETE FROM lines WHERE id NOT IN (SELECT line_id FROM job_lines)")
        return removed

    # ---- reading (for the Matcher) ---------------------------------------------

    def last_collected(self):
        row = self.db.execute("SELECT value FROM meta WHERE key = 'last_collected'").fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def count_jobs(self):
        return self.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    def load_for_matching(self):
        """Everything the Matcher needs, in one read.

        Returns (jobs, vectors): `jobs` is a list of dicts, each with
        "line_rows" (row numbers into `vectors`) and "lines" (the texts);
        `vectors` is an (n_lines, 384) float32 array of unique line embeddings.
        """
        line_rows, texts, blobs = {}, [], []
        for line_id, text, blob in self.db.execute("SELECT id, text, embedding FROM lines ORDER BY id"):
            line_rows[line_id] = len(texts)
            texts.append(text)
            blobs.append(blob)
        vectors = (
            np.frombuffer(b"".join(blobs), dtype=np.float32).reshape(-1, DIMENSIONS)
            if blobs else np.zeros((0, DIMENSIONS), dtype=np.float32)
        )

        links = {}
        for job_id, line_id in self.db.execute("SELECT job_id, line_id FROM job_lines ORDER BY job_id, position"):
            links.setdefault(job_id, []).append(line_rows[line_id])

        self.db.row_factory = sqlite3.Row
        try:
            rows = self.db.execute("SELECT * FROM jobs").fetchall()
        finally:
            self.db.row_factory = None
        jobs = []
        for row in rows:
            job = dict(row)
            job["locations"] = json.loads(job["locations"])
            job["states"] = json.loads(job["states"])
            job["remote"] = bool(job["remote"])
            job["internship"] = bool(job["internship"])
            job["line_rows"] = links.get(job["id"], [])
            job["lines"] = [texts[i] for i in job["line_rows"]]
            jobs.append(job)
        return jobs, vectors
