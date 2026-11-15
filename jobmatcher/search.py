"""One search, start to finish: the second half of the architecture.

    resume PDF -> Resume Reader -> embeddings -> Matcher (with stored jobs) -> results

The User Interface calls SearchService.search(); everything stays in memory on
this computer. Stored jobs are loaded once and reloaded only when the daily
update has changed them.
"""

from dataclasses import dataclass
from datetime import timedelta

from jobmatcher.embedder import Embedder
from jobmatcher.matcher import TOP_N, match, passes_location
from jobmatcher.resume import read_resume
from jobmatcher.store import DEFAULT_PATH, JobStore, utcnow

STALE_AFTER = timedelta(days=1)


class NoJobsError(Exception):
    """The store is empty: jobs have never been collected."""


@dataclass
class SearchResult:
    matches: list
    resume_lines: list  # what the Resume Reader found, so the user can check it
    jobs_searched: int  # after the location filter


class SearchService:
    def __init__(self, store_path=DEFAULT_PATH, embedder=None):
        self.store_path = store_path
        self.embedder = embedder or Embedder()
        self._loaded_at = None
        self._jobs, self._vectors = [], None

    def status(self):
        """(number of jobs, when they were collected, whether that's over a day ago)."""
        store = JobStore(self.store_path)
        try:
            collected = store.last_collected()
            return store.count_jobs(), collected, collected is None or utcnow() - collected > STALE_AFTER
        finally:
            store.close()

    def _load(self):
        store = JobStore(self.store_path)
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
        lines = read_resume(pdf_bytes)  # checks the file before any other work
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
