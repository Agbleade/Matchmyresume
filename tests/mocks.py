"""Mock implementations of the interfaces in jobmatcher/interfaces.py.

Each one stands in for an external dependency so tests are fast, offline and
predictable:

- MockEmbeddingModel  -> the AI model (sentence-transformers / MiniLM)
- InMemoryJobStore    -> the SQLite database
- MockResumeReader    -> the PDF library
- MockJobSource       -> the Greenhouse / Lever APIs over the internet

Because SearchService, collect() and update.run() depend on the interfaces
(not on the real classes), these can be passed in unchanged: that is the
Dependency Inversion refactor paying off.
"""

import hashlib
from datetime import datetime, timezone

import numpy as np

from jobmatcher.embedder import DIMENSIONS
from jobmatcher.interfaces import EmbeddingModel, JobReader, JobSource, ResumeReader


class ModelUnavailable(Exception):
    """What a real AI service might raise when it is down."""


class MockEmbeddingModel(EmbeddingModel):
    """A fake AI model: returns made-up vectors with no model and no network.

    Every distinct text gets its own fixed direction, so the same text always
    has similarity 1.0 with itself and about 0 with any other text. `aliases`
    makes two different texts mean the same thing, e.g. {"SQL": "Databases"},
    to fake "the model sees these as similar".
    """

    def __init__(self, aliases=None, fail=False):
        self.aliases = aliases or {}
        self.fail = fail
        self.calls = []  # every batch of texts the code asked for

    def encode(self, texts):
        texts = list(texts)
        self.calls.append(texts)
        if self.fail:
            raise ModelUnavailable("the embedding service is down")
        vectors = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        for i, text in enumerate(texts):
            key = self.aliases.get(text, text)
            seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "little")
            vector = np.random.default_rng(seed).standard_normal(DIMENSIONS)
            vectors[i] = vector / np.linalg.norm(vector)
        return vectors


class InMemoryJobStore(JobReader):
    """A fake database: jobs held in a Python list, built with any EmbeddingModel."""

    def __init__(self, embedder: EmbeddingModel, jobs=(), collected=None):
        self.collected = collected
        self.closed = 0
        self.loads = 0
        self._jobs, texts = [], []
        for spec in jobs:
            rows = []
            for line in spec["lines"]:
                if line not in texts:
                    texts.append(line)
                rows.append(texts.index(line))
            self._jobs.append({
                "id": len(self._jobs) + 1, "source": "greenhouse", "source_id": spec["id"],
                "title": spec.get("title", f"Job {spec['id']}"), "company": spec.get("company", "Acme"),
                "url": f"https://example.com/{spec['id']}", "locations": ["Chicago, IL"],
                "us_status": "us", "states": list(spec.get("states", ["IL"])), "remote": spec.get("remote", False),
                "level": "entry", "internship": False, "education": None,
                "line_rows": rows, "lines": list(spec["lines"]),
            })
        self._vectors = embedder.encode(texts) if texts else np.zeros((0, DIMENSIONS), dtype=np.float32)

    def last_collected(self):
        return self.collected

    def count_jobs(self):
        return len(self._jobs)

    def load_for_matching(self):
        self.loads += 1
        return self._jobs, self._vectors

    def close(self):
        self.closed += 1


class MockResumeReader(ResumeReader):
    """A fake PDF reader: ignores the bytes and returns the lines it was given."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.received = []

    def read(self, data):
        self.received.append(data)
        return list(self.lines)


class MockJobSource(JobSource):
    """A fake job board API: `fetch` calls the given function instead of the internet."""

    def __init__(self, name, fetch_function):
        self.name = name
        self._fetch = fetch_function
        self.asked = []

    def fetch(self, company):
        self.asked.append(company.token)
        return self._fetch(company)


NOW = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)
