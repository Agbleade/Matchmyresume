"""One search, start to finish: the second half of the architecture.

    resume PDF -> Resume Reader -> embeddings -> Matcher (with stored jobs) -> results

The User Interface calls SearchService.search(); everything stays in memory on
this computer. Stored jobs are loaded once and reloaded only when the daily
update has changed them.

Project 2 (Dependency Inversion): SearchService no longer creates a SQLite
JobStore or the MiniLM model itself. It is handed abstractions (JobReader,
EmbeddingModel, ResumeReader) by jobmatcher/wiring.py, so the model or the
database can be swapped, and tests can pass in mocks.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from jobmatcher.interfaces import EmbeddingModel, JobReader, ResumeReader
from jobmatcher.matcher import TOP_N, match, passes_location

STALE_AFTER = timedelta(days=1)


class NoJobsError(Exception):
    """The store is empty: jobs have never been collected."""


@dataclass
class SearchResult:
    matches: list
    resume_lines: list  # what the Resume Reader found, so the user can check it
    jobs_searched: int  # after the location filter


class SearchService:
    def __init__(self, open_jobs: Callable[[], JobReader], embedder: EmbeddingModel, resume_reader: ResumeReader):
        # open_jobs is a factory, not one open store: a SQLite connection can't be
        # shared between Streamlit's threads, so each call opens its own.
        self.open_jobs = open_jobs
        self.embedder = embedder
        self.resume_reader = resume_reader
        self._loaded_at = None
        self._jobs, self._vectors = [], None

    def status(self):
        """(number of jobs, when they were collected, whether that's over a day ago)."""
        store = self.open_jobs()
        try:
            collected = store.last_collected()
            stale = collected is None or datetime.now(timezone.utc) - collected > STALE_AFTER
            return store.count_jobs(), collected, stale
        finally:
            store.close()

    def _load(self):
        store = self.open_jobs()
        try:
            collected = store.last_collected()
            if self._vectors is None or collected != self._loaded_at:
                self._jobs, self._vectors = store.load_for_matching()
                self._loaded_at = collected
        finally:
            store.close()

    def warm_up(self):
        """Load the model and the stored jobs now, so the first search isn't the slow one."""
        self.embedder.encode(["warm up"])
        self._load()

    def search(self, pdf_bytes, state=None, top_n=TOP_N):
        """Raises ResumeError (bad resume) or NoJobsError (nothing collected yet)."""
        lines = self.resume_reader.read(pdf_bytes)  # checks the file before any other work
        self._load()
        if not self._jobs:
            raise NoJobsError("No jobs have been collected yet. Run the job update first.")
        vectors = self.embedder.encode(lines)
        searched = sum(1 for job in self._jobs if passes_location(job, state))
        return SearchResult(
            matches=match(lines, vectors, self._jobs, self._vectors, state=state, top_n=top_n),
            resume_lines=lines,
            jobs_searched=searched,
        )
