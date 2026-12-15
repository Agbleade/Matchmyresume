"""The abstractions (interfaces) the rest of the code depends on.

Project 2 refactoring. In Project 1 the high-level code named the concrete,
low-level pieces directly: the search created a SQLite JobStore and a
MiniLM Embedder itself, and the Collector had a hard-coded dict of lambdas for
Greenhouse and Lever. So swapping the model, the database or adding a job
source meant editing the high-level code, and testing it meant using the
real model and a real database.

Now both sides depend on these small abstract classes instead:

    SearchService --> EmbeddingModel  <|-- SentenceTransformerEmbedder (MiniLM)
                  --> JobReader       <|-- JobStore (SQLite)
                  --> ResumeReader    <|-- PdfResumeReader
    collect()     --> JobSource       <|-- GreenhouseSource, LeverSource
    update.run()  --> JobWriter       <|-- JobStore (SQLite)

- Dependency Inversion (D): high-level modules (search, update, collector)
  depend on these abstractions, not on SQLite, sentence-transformers or a
  particular job board.
- Open/Closed (O): a new job source, model or database is a new subclass;
  the code that uses it does not change.
- Interface Segregation (I): the search only reads jobs, so it sees JobReader
  (3 methods); only the daily update sees JobWriter.
- Liskov Substitution (L): any subclass can stand in for its base, e.g. the
  tests' MockEmbeddingModel runs the real search unchanged.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # only for type hints; avoids an import cycle at runtime
    from jobmatcher.collector import Company
    from jobmatcher.postings import RawPosting


class EmbeddingModel(ABC):
    """Turns text into vectors on the shared "map of meaning"."""

    @abstractmethod
    def encode(self, texts) -> np.ndarray:
        """Return a (len(texts), dimensions) float32 array of unit-length vectors."""


class ResumeReader(ABC):
    """Turns an uploaded resume file into the lines to match."""

    @abstractmethod
    def read(self, data: bytes) -> list[str]:
        """Return the resume's lines, or raise ResumeError with a message for the user."""


class JobReader(ABC):
    """What the search side needs from storage: read-only."""

    @abstractmethod
    def last_collected(self) -> datetime | None:
        """When jobs were last collected, or None if never."""

    @abstractmethod
    def count_jobs(self) -> int:
        """How many jobs are stored."""

    @abstractmethod
    def load_for_matching(self) -> tuple[list[dict], np.ndarray]:
        """Every job (with its line_rows) and one array of all line vectors."""

    def close(self) -> None:
        """Release the connection, if there is one."""


class JobWriter(ABC):
    """What the daily update needs from storage."""

    @abstractmethod
    def save_jobs(self, jobs, embedder: EmbeddingModel, now=None) -> int:
        """Insert or refresh jobs; embed only new lines. Return how many lines were new."""

    @abstractmethod
    def remove_jobs(self, keys) -> int:
        """Delete jobs by (source, source_id). Return how many went."""

    @abstractmethod
    def cleanup(self, now=None) -> int:
        """Delete jobs not seen for a while. Return how many went."""

    @abstractmethod
    def count_jobs(self) -> int:
        """How many jobs are stored."""


class JobSource(ABC):
    """One job board API (Greenhouse, Lever, ...). Adding a source = adding a subclass."""

    name: str  # matches the "source" column of data/companies.csv

    @abstractmethod
    def fetch(self, company: Company) -> list[RawPosting]:
        """Return the company's valid postings, or raise (e.g. SourceError) if the board can't be read."""
