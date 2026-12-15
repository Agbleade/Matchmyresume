# REFACTORING.md: Project 2 (SOLID refactor of MatchMyResume)

Project 1 worked, but its high-level code was **welded to its low-level details**. The search built its own SQLite store and its own MiniLM model. The collector had a hard-coded table of job boards. Changing the model or the database, adding a job source, or testing the search without a 90 MB model and a real database file all meant editing the code that should not care.

Project 2 applies two SOLID principles in full, plus two more that follow from them:

| Principle | Where | Problem it solved |
| --- | --- | --- |
| **D: Dependency Inversion** (main) | `SearchService`, `update.run`, `collect()` depend on the interfaces in `jobmatcher/interfaces.py` | The search could not run without SQLite and the real AI model, so the model and database couldn't be swapped or mocked |
| **O: Open/Closed** (main) | `JobSource` subclasses (`GreenhouseSource`, `LeverSource`) | Adding a job board meant editing `collector.py` and `postings.py` |
| I: Interface Segregation | `JobReader` (search) vs `JobWriter` (daily update) | The search could call `save_jobs` and `cleanup` though it only ever reads |
| L: Liskov Substitution | Every implementation, real or mock, can replace its interface | Shown by tests that run the real `SearchService` on mocks, and give the same answers on SQLite and in-memory stores |

The new interfaces live in `jobmatcher/interfaces.py`:

```text
EmbeddingModel  <- SentenceTransformerEmbedder (MiniLM)   | MockEmbeddingModel (tests)
ResumeReader    <- PdfResumeReader (pypdf)                | MockResumeReader (tests)
JobReader       <- JobStore (SQLite)                      | InMemoryJobStore (tests)
JobWriter       <- JobStore (SQLite)                      | unittest.mock.Mock(spec=JobWriter) (tests)
JobSource       <- GreenhouseSource, LeverSource          | MockJobSource (tests)
```

---

## 1. Dependency Inversion Principle (D)

> High-level modules should not depend on low-level modules. Both should depend on abstractions.

### Why: the technical debt in Project 1

`SearchService` is the high-level policy: read the resume, embed it, match it against the jobs. In Project 1 it **imported and constructed** three low-level details itself:

- the SQLite `JobStore`;
- the sentence-transformers `Embedder`;
- the pypdf function `read_resume`.

This caused three problems:

1. **Swapping the model** (say, a bigger model or a hosted embedding API) meant editing `search.py`.
2. **Swapping the database** (say, a vector database) meant editing `search.py`.
3. **Testing** the search always needed a real database file, and always used the real PDF parser.

### Before (Project 1, `jobmatcher/search.py`)

```python
from jobmatcher.embedder import Embedder                      # concrete AI model
from jobmatcher.resume import read_resume                     # concrete PDF parser
from jobmatcher.store import DEFAULT_PATH, JobStore, utcnow   # concrete SQLite store

class SearchService:
    def __init__(self, store_path=DEFAULT_PATH, embedder=None):
        self.store_path = store_path
        self.embedder = embedder or Embedder()      # builds the real model itself

    def _load(self):
        store = JobStore(self.store_path)           # always SQLite
        ...

    def search(self, pdf_bytes, state=None, top_n=TOP_N):
        lines = read_resume(pdf_bytes)              # always pypdf
```

### After (Project 2)

**Step 1: the abstractions** (`jobmatcher/interfaces.py`)

```python
class EmbeddingModel(ABC):
    @abstractmethod
    def encode(self, texts) -> np.ndarray: ...

class ResumeReader(ABC):
    @abstractmethod
    def read(self, data: bytes) -> list[str]: ...

class JobReader(ABC):
    @abstractmethod
    def last_collected(self): ...
    @abstractmethod
    def count_jobs(self) -> int: ...
    @abstractmethod
    def load_for_matching(self): ...
```

**Step 2: the high-level class depends only on them** (`jobmatcher/search.py`)

```python
from jobmatcher.interfaces import EmbeddingModel, JobReader, ResumeReader

class SearchService:
    def __init__(self, open_jobs: Callable[[], JobReader], embedder: EmbeddingModel, resume_reader: ResumeReader):
        self.open_jobs = open_jobs          # a factory: SQLite connections can't cross Streamlit's threads
        self.embedder = embedder
        self.resume_reader = resume_reader

    def search(self, pdf_bytes, state=None, top_n=TOP_N):
        lines = self.resume_reader.read(pdf_bytes)
        self._load()                        # calls self.open_jobs()
        vectors = self.embedder.encode(lines)
        ...
```

**Step 3: the low-level classes implement the abstractions**

```python
class SentenceTransformerEmbedder(EmbeddingModel): ...   # embedder.py
class JobStore(JobReader, JobWriter): ...                 # store.py
class PdfResumeReader(ResumeReader): ...                  # resume.py
```

**Step 4: one composition root chooses the concrete classes** (`jobmatcher/wiring.py`)

```python
def build_search_service(store_path=DEFAULT_PATH, embedder=None) -> SearchService:
    return SearchService(
        open_jobs=lambda: JobStore(store_path),
        embedder=embedder or SentenceTransformerEmbedder(),
        resume_reader=PdfResumeReader(),
    )
```

`app.py` now calls `build_search_service()` instead of `SearchService(embedder=Embedder())`. The same applies to the daily update: `update.run(store: JobWriter, embedder: EmbeddingModel, ...)` only uses the interfaces.

### Result

- **Swapping the model or the database is a one-line change** in `wiring.py`. A `HostedEmbedder(EmbeddingModel)` or `VectorDbStore(JobReader)` would drop in, and `SearchService` stays as it is.
- **The search is testable with mocks.** `tests/test_mocked_services.py` runs the real `SearchService` with `MockEmbeddingModel`, the fake AI service: it returns made-up vectors, never loads a model and never calls a network. It also uses `InMemoryJobStore` (a fake database) and `MockResumeReader`. One test even builds the model from `unittest.mock.Mock(spec=EmbeddingModel)` and checks that `encode` was called with the resume lines.

---

## 2. Open/Closed Principle (O)

> Software entities should be open for extension but closed for modification.

### Why: the technical debt in Project 1

Two places had to be **edited** every time a new job board was added:

1. `collector.py` held a hard-coded dictionary of lambdas, one per source.
2. `postings.py` rejected any source that wasn't on a fixed list. The list still said `("greenhouse", "lever")`, a leftover from replacing The Muse in Project 1B. That swap had required exactly these edits.

### Before (Project 1)

```python
# collector.py
from jobmatcher.sources import greenhouse, lever

# One entry per source. Adding a source means adding an adapter and one line here.
ADAPTERS = {
    "greenhouse": lambda company: greenhouse.fetch_company(company.token),
    "lever": lambda company: lever.fetch_company(company.token, company_name=company.name),
}

def collect(companies, adapters=ADAPTERS):
    ...
    postings = adapters[company.source](company)
```

```python
# postings.py
SOURCES = ("greenhouse", "lever")
...
if self.source not in SOURCES:
    raise InvalidPosting(f"unknown source {self.source!r}")
```

### After (Project 2)

**An abstraction for "a job board"** (`interfaces.py`)

```python
class JobSource(ABC):
    name: str                                    # matches the "source" column of companies.csv

    @abstractmethod
    def fetch(self, company: Company) -> list[RawPosting]: ...
```

**Each board is an extension: a subclass** (`sources/greenhouse.py`, `sources/lever.py`)

```python
class GreenhouseSource(JobSource):
    name = "greenhouse"

    def __init__(self, session=None, sleep=None):
        self.session, self.sleep = session, sleep    # injectable: tests never touch the internet

    def fetch(self, company):
        return fetch_company(company.token, session=self.session, sleep=self.sleep)

class LeverSource(JobSource):
    name = "lever"

    def fetch(self, company):
        return fetch_company(company.token, company_name=company.name, session=self.session, sleep=self.sleep)
```

**The collector is closed for modification: it works with any `JobSource`** (`collector.py`)

```python
DEFAULT_SOURCES: tuple[JobSource, ...] = (GreenhouseSource(), LeverSource())

def collect(companies, sources=DEFAULT_SOURCES):
    by_name = {source.name: source for source in sources}
    ...
    postings = by_name[company.source].fetch(company)
```

`RawPosting` now only checks that a source name is present, not that it is on a fixed list.

### Result

Adding, say, Ashby means writing `class AshbySource(JobSource)` and listing it in `DEFAULT_SOURCES` (or passing it in). `collect()`, `load_companies()`, `RawPosting`, the Processor and the Store do not change. The test `test_a_new_source_plugs_in_without_changing_collect` proves it: it adds an "ashby" source that the code has never heard of, and it collects postings. Writing that test **found** the leftover `SOURCES` list in `postings.py`, which still blocked new sources. That's how it was caught and removed.

---

## 3. Also applied

**Interface Segregation (I).** Storage is split into two small interfaces:

- `JobReader` has 3 read methods, the only ones the search needs.
- `JobWriter` has save, remove and clean-up, used only by the daily update.

`SearchService` cannot even see `save_jobs`. A test fakes the whole `JobWriter` with `Mock(spec=JobWriter)` to check `update.run`. `JobStore` implements both interfaces.

**Liskov Substitution (L).** Any subclass can stand in for its base:

- `MockEmbeddingModel` and `SentenceTransformerEmbedder` are interchangeable to `SearchService`.
- `InMemoryJobStore` and the SQLite `JobStore` are too. `test_the_real_sqlite_store_and_the_mock_store_give_the_same_matches` checks that both give identical results.
- Abstract base classes stop an incomplete implementation from even being created (`test_interfaces_cannot_be_used_without_implementing_them`).

---

## 4. Tests and mocks

| File | What it mocks | Tests |
| --- | --- | --- |
| `tests/mocks.py` | `MockEmbeddingModel` (AI service), `InMemoryJobStore` (DB), `MockResumeReader` (PDF library), `MockJobSource` (job board APIs) | n/a |
| `tests/test_mocked_services.py` | All of the above, plus `unittest.mock.Mock(spec=...)` | 32 new tests |
| `tests/fakes.py` (Project 1) | `FakeSession`: a fake HTTP connection for the Greenhouse and Lever adapters | used by the adapter tests |
| `tests/fake_embedder.py` (Project 1, now an `EmbeddingModel`) | a word-based fake model for store and processor tests | used by many tests |

**Total: 279 tests, all passing in about 3 seconds**, with no network, no model download and no shared database. GitHub Actions runs them on every push (`.github/workflows/tests.yml`).

## 5. What did not change

The behaviour is the same: the same jobs, scores, labels and top 5. The 247 tests from Project 1 still pass. A few were updated to the new constructors (in `test_search`, `test_collector` and `test_update`). One was replaced: the test that rejected an unknown source now checks that a new source name is accepted. The matching rules, the SQLite schema and the user interface are untouched.
