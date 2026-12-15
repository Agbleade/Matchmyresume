"""Composition root: the one place that picks the concrete classes.

Everything else depends on the interfaces in jobmatcher/interfaces.py. To swap
the model or the database, change a line here (or pass different objects in);
SearchService itself does not change.
"""

from pathlib import Path

from jobmatcher.embedder import SentenceTransformerEmbedder
from jobmatcher.interfaces import EmbeddingModel
from jobmatcher.resume import PdfResumeReader
from jobmatcher.search import SearchService
from jobmatcher.store import DEFAULT_PATH, JobStore


def build_search_service(store_path: Path = DEFAULT_PATH, embedder: EmbeddingModel | None = None) -> SearchService:
    """The search as the app runs it: SQLite jobs, the MiniLM model, PDF resumes."""
    return SearchService(
        open_jobs=lambda: JobStore(store_path),
        embedder=embedder or SentenceTransformerEmbedder(),
        resume_reader=PdfResumeReader(),
    )
