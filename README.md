# MatchMyResume

[![Tests](https://github.com/Agbleade/Matchmyresume/actions/workflows/tests.yml/badge.svg)](https://github.com/Agbleade/Matchmyresume/actions/workflows/tests.yml)

Matches your resume to **entry-level US jobs** by meaning, not keywords, and shows **which requirements you meet**.

Upload a PDF resume. You get your top 5 matches (up to 20 if you ask), each labelled **Strong**, **Partial** or **Low**, with "you meet 3 of 4 requirements" and an explanation of which line in your resume covered each requirement. Everything runs on your own computer: **your resume is never saved or sent anywhere**.

This started as a hand-drawn design for CS325 (Project 1A). It was built for Project 1B and tested against real job postings, then refactored for Project 2 with SOLID principles, mock-based tests, Docker and CI.

| Document | What's in it |
| --- | --- |
| [REFACTORING.md](REFACTORING.md) | **Project 2:** the SOLID principles applied, why, and before/after code |
| [docs/uml/class-diagram.png](docs/uml/class-diagram.png) | **Project 2:** UML class diagram ([SVG](docs/uml/class-diagram.svg), [Mermaid source](docs/uml/class-diagram.mmd)) |
| [docs/uml/sequence-diagram.png](docs/uml/sequence-diagram.png) | **Project 2:** UML sequence diagram of one search ([SVG](docs/uml/sequence-diagram.svg), [Mermaid source](docs/uml/sequence-diagram.mmd)) |
| [CHANGELOG.md](CHANGELOG.md) | Every difference from the 1A design, and why |
| [docs/architecture.md](docs/architecture.md) | Updated Level 1, 2 and 3 diagrams |
| [docs/sample-run.png](docs/sample-run.png) | Top 5 results for the sample CS resume |
| [job-matcher-design.md](job-matcher-design.md) | The full design with the evidence behind each decision |

![Sample run: top 5 matches for the sample CS new-grad resume](docs/sample-run.png)

## Quick start with Docker (no Python needed)

The image contains the app, the `all-MiniLM-L6-v2` model and a snapshot of the job database, so it runs offline.

**Pull the published image and run it:**

```powershell
docker pull DOCKERHUB_USER/matchmyresume:latest
docker run --rm -p 8501:8501 DOCKERHUB_USER/matchmyresume:latest
```

Then open **http://localhost:8501**. Press `Ctrl+C` in the terminal to stop it.

**Or build the image yourself** from this repository:

```powershell
docker build -t matchmyresume .
docker run --rm -p 8501:8501 matchmyresume
```

**Optional:** keep the job database between runs and refresh it from inside the container:

```powershell
docker run --rm -p 8501:8501 -v matchmyresume-data:/app/data matchmyresume
docker run --rm -v matchmyresume-data:/app/data matchmyresume python -m jobmatcher.update
```

## How it works

The system has two halves that never run at the same time:

```
DAILY UPDATE (6 AM, nobody waiting)                       SEARCH (seconds, while you wait)

 company list ──► Job Collector ──► Job Processor           your PDF ──► Resume Reader
 (63 companies)    Greenhouse &      US only, entry level,                 lines, contact details removed
                   Lever adapters    requirement lines, tags                   │
                                          │                                    ▼
                                          ▼                    embedding model (the same one)
                                     Job Store (SQLite) ◄──────────────────────┤
                                     jobs + one embedding                      ▼
                                     per unique requirement ──────────────► Matcher ──► top 5 + reasons
```

1. **Job Collector** (`jobmatcher/collector.py`, `jobmatcher/sources/`) fetches every company's public job board (Greenhouse and Lever, no key needed) and turns each job into one common `RawPosting` format.
2. **Job Processor** (`jobmatcher/processor.py`, `text.py`, `location.py`, `level.py`) works through each posting:
   - keeps US jobs;
   - extracts the requirement bullets;
   - drops senior roles and jobs asking for 3+ years of experience;
   - tags remote work, "level not stated", internships, and degree required or preferred;
   - removes duplicates.
3. **Job Store** (`jobmatcher/store.py`, `embedder.py`) saves jobs in SQLite. Each requirement line is turned into 384 numbers by the `all-MiniLM-L6-v2` model, which places it on a "map of meaning", once per unique line.
4. **Resume Reader** (`jobmatcher/resume.py`) reads the PDF, rejects scans with a clear message, removes contact details, and splits the text into lines.
5. **Matcher** (`jobmatcher/matcher.py`) scores each job:
   - a requirement is covered when a resume line is close enough in meaning (similarity of 0.5 or more);
   - score = covered ÷ total;
   - Strong needs 60% or more *and* at least 3 requirements;
   - results are sorted by label, then score, then how close the matches were;
   - the same job posted in many towns is shown once.
6. **User Interface** (`app.py`) is a local Streamlit page.

### Code design (Project 2)

The high-level code depends on **interfaces**, not on SQLite, the AI model or a particular job board (Dependency Inversion). New job boards are added as new classes, without editing the collector (Open/Closed). See [REFACTORING.md](REFACTORING.md) and the [class diagram](docs/uml/class-diagram.png).

| Interface (`jobmatcher/interfaces.py`) | Real implementation | Test mock (`tests/mocks.py`) |
| --- | --- | --- |
| `EmbeddingModel` | `SentenceTransformerEmbedder` (MiniLM) | `MockEmbeddingModel` |
| `JobReader` / `JobWriter` | `JobStore` (SQLite) | `InMemoryJobStore` |
| `ResumeReader` | `PdfResumeReader` | `MockResumeReader` |
| `JobSource` | `GreenhouseSource`, `LeverSource` | `MockJobSource` |

`jobmatcher/wiring.py` is the one place that picks the real classes (`build_search_service()`).

## Setup for developers (Windows)

You need Python 3.11 or newer. The first setup downloads about 1 GB (PyTorch and the model).

```powershell
git clone https://github.com/Agbleade/Matchmyresume.git
cd Matchmyresume
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS or Linux, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`. Versions are pinned in `requirements.txt`. To get a smaller CPU-only PyTorch (as Docker and CI do), run `pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu` before the line above.

## Use it

**1. Collect jobs** (about 5 minutes the first time; later runs only embed new lines):

```powershell
.venv\Scripts\python.exe -m jobmatcher.update
```

**2. Start the app**, which opens in your browser:

```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

Upload your resume, or choose **Try a sample resume** to see results for one of the three fictional people in `data/samples/`.

**3. Optional: update every morning.** This registers a Windows scheduled task, so run it only if you want one:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_update.ps1
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q          # all 279 tests, about 3 seconds
.venv\Scripts\python.exe -m pytest -v tests/test_mocked_services.py   # the Project 2 mock tests
```

The tests never touch the internet, the real AI model or the real database:

- **AI model:** `MockEmbeddingModel` returns fake vectors with no model and no network. It can also simulate an outage (`fail=True`).
- **Database:** `InMemoryJobStore` holds jobs in a list. Store tests use a temporary SQLite file.
- **Job board APIs:** `MockJobSource` and `FakeSession` return canned answers, including 503 errors and timeouts.
- **`unittest.mock`:** `Mock(spec=EmbeddingModel)` and `Mock(spec=JobWriter)` check which calls were made.

**Continuous integration:** [GitHub Actions](.github/workflows/tests.yml) runs the whole suite on every push and pull request, then checks that the Docker image builds.

## Useful scripts

| Script | What it does |
| --- | --- |
| `scripts/find_companies.py name …` | Checks whether a company has a Greenhouse or Lever board, and counts its US and likely entry-level jobs |
| `scripts/try_search.py resume.pdf --state IL` | Runs a search from the command line and shows the matched lines |
| `scripts/cache_collection.py` | Collects once into `data/cache/` so you can develop without calling 63 job boards every time (then `python -m jobmatcher.update --from-cache`) |
| `scripts/check_requirements.py` | Measures how requirement lines were found across all cached postings |
| `scripts/make_samples.py` | Rebuilds the sample resume PDFs |

## Data sources and their rules

- **Greenhouse Job Board API:** the docs say "Job Board data is publicly available, so authentication is not required for any GET endpoints."
- **Lever Postings API:** the docs say it is "designed to help you create a job site"; only submitting applications needs a key.
- Each result links back to the original posting, where you apply.
- **Not used:**
  - The Muse API: shut down (it returned 404 in November 2026).
  - Adzuna and Jooble: they only give description snippets, with no requirements to match on.
  - USAJOBS: most federal jobs are open only to US citizens.
  - Scraping LinkedIn, Indeed or Workday: against their terms, and fragile.

## Privacy

- The resume is read in memory, matched, and discarded. It is never written to disk or sent over the network.
- Names, emails, phone numbers, links and addresses are removed before matching.
- The model runs locally and loads without contacting the internet after the first download.
- Streamlit's usage statistics are turned off (`.streamlit/config.toml`).
- The only network traffic is the daily download of public job postings.

## Known limitations

- **Coverage is the company list.** There are 63 companies, mostly tech, plus retail, finance, healthcare and media. Employers on Workday and similar systems (many hospitals, banks and universities) aren't included.
- **Similarity measures topic, not proof.** "2+ years of software engineering experience" can be "covered" by a resume line that is about software engineering. Read "Why this job?" before you apply.
- **About 9% of postings** have no clear requirements section, so their lines come from other bullets or sentences, which is noisier.
- **Text PDFs only, and English only.** Scanned resumes are detected and rejected with a message.
- **Planned:**
  - a work-authorization and visa-sponsorship tag, important for international students;
  - letting users add their own companies.
