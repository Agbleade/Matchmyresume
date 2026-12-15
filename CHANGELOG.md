# Change Log: Project 1B vs. the Project 1A Design

Project 1A (submitted 2026-10-16) was the plan. This file lists every way the built system differs from it, and why. Most changes came from testing against **real data**: something that looked right on paper turned out wrong once real job postings and resumes went through it.

The full reasoning and evidence for each change is in [job-matcher-design.md](job-matcher-design.md).

## What stayed the same

These parts of the 1A design were built as planned:

- **Architecture:** six modules (Collector, Processor, Store, Resume Reader, Matcher, Interface) in two halves. A daily update runs with nobody waiting; a search runs while the user waits.
- **Matching method:** sentence embeddings (`all-MiniLM-L6-v2`), compared requirement by requirement, with a requirement covered at cosine similarity ≥ 0.5.
- **Score:** covered ÷ total requirements. The labels Strong (60%+), Partial (40–59%) and Low (1–39%) are kept, and 0% jobs are hidden.
- **Storage, interface, and privacy:** SQLite, a local Streamlit app, and a resume that is never saved or sent anywhere.
- **Tags:** remote, "level not stated", and education required or preferred.
- **Rules:** the location filter (a state or remote), duplicate removal, the 3-day "not seen" clean-up, and the scanned-PDF error message.

## Changes

| # | 1A design said | Built system does | Why | Code |
| --- | --- | --- | --- | --- |
| 1 | **The Muse API** is the only job source | **Greenhouse and Lever** public job board APIs, for **63 companies** listed in `data/companies.csv` | The Muse API was shut down: it returned 404 and its developer docs now redirect to its About page. Adzuna and Jooble only return 150-character snippets, so there are no requirement bullets to match on. USAJOBS jobs are mostly for US citizens only. Greenhouse and Lever give full postings and need no key. | `jobmatcher/sources/`, `data/companies.csv` |
| 2 | One Collector that calls one API | **One adapter per source**, all producing one common `RawPosting` format, plus a **company list** | Greenhouse and Lever work one company at a time, and each sends different fields. Adapters keep the rest of the system unaware of where a job came from, so adding a source means adding one adapter. | `jobmatcher/postings.py`, `jobmatcher/collector.py` |
| 3 | An API key stored in `.env` | **No key at all** | Greenhouse and Lever job boards are public. There are no secrets to protect or leak. | n/a |
| 4 | Jobs filtered to "Entry Level" by The Muse | **The Processor decides the level** | Company boards list every job, from interns to directors. Of 11,097 postings, 5,348 were dropped as not entry level. | `jobmatcher/level.py` |
| 5 | Exclude jobs asking for **5+ years** | Exclude jobs asking for **3+ years**; 0–2 years counts as entry level | Real postings said "1+", "3+" and "4+". 3–4 years means real work history, not a first job. A years phrase only counts near "experience", so "must be 18 years or older" is ignored. | `MAX_ENTRY_YEARS` in `level.py` |
| 6 | Senior words in the title exclude a job | Same, plus **level III and up** is excluded and **strong entry titles override** "Manager" or "Lead" (for example "Associate Product Manager" and "Assistant Store Manager") | Without the override, real entry-level jobs were being thrown away. | `level.py` |
| 7 | (internships not covered) | **Internships kept and tagged** | Students are among the users. | `level.py`, `app.py` |
| 8 | Ranking by score only | **"Middle path":** Strong needs **at least 3 requirement lines**; sort by **label, then score, then average similarity** | A job with only 2 easy requirements could score 100% and outrank a detailed job that fits better. Decided 2026-11-02 using the Job A/B and E/F examples. | `jobmatcher/matcher.py` |
| 9 | Every requirement line counts in the score | **Degree, graduation-date and availability lines feed the education tag only; they're not scored** | The model measures topic, not whether a requirement is met. In real searches, "High school diploma" "covered" "graduate with a Master's or PhD" (0.52). Part 1 already said education is a tag, not a ranking factor. | `NOT_SCORED` in `level.py`, `processor.py` |
| 10 | Delete jobs **posted more than 60 days ago** | **Rule dropped**; only the 3-day "not seen" rule remains | On the first real run it deleted 1,715 of 2,526 jobs that were still open. Company boards keep roles open for months, and a job still on its board is still open. | `jobmatcher/store.py` |
| 11 | Rejected or changed jobs leave after the 3-day clean-up | **A job collected today but rejected by the Processor is removed at once** | Otherwise a fixed rule (such as a UK location now recognised) waited 3 days to take effect. | `jobmatcher/update.py` |
| 12 | A requirements table with one embedding per job line | **One embedding per unique line**, shared by every job that uses it | 2,515 jobs have about 25,000 lines but only about 8,000 different ones. A daily update now embedded only 167 new lines. | `store.py` |
| 13 | Each skill is one resume line | Each skill **and** the whole skills line are kept | "Python" alone scored 0.45 against "Experience coding in Python or SQL, R; … pandas". The whole skills line scored 0.69. The Matcher takes each requirement's best resume line, so keeping both only helps. | `split_skill_list` in `jobmatcher/resume.py` |
| 14 | (not planned) | **The same job posted in many places is shown once**, listing its other locations | One Gopuff job appeared in 144 California stores and filled the whole results list. | `group_same_job` in `matcher.py` |
| 15 | Show the **top 20** | Show the **top 5** by default (the user can choose 10 or 20) | Project 1B asks for the top 5. | `TOP_N` in `matcher.py`, `app.py` |
| 16 | If the data is over a day old when the app opens, collect first | The app **shows the data's age and offers a "Refresh jobs" button**; searching still works on older data | Collecting takes about 4 minutes. Making the user wait before every search is worse than searching day-old jobs. | `app.py` |
| 17 | The model downloads once, then runs offline | Same, and enforced: it loads **from the local copy without contacting the internet** | The first build was quietly checking Hugging Face on every load, which broke the privacy promise. | `jobmatcher/embedder.py` |
| 18 | Location: US only, with state and remote | Same rules, but it now **recognises many more ways of writing places**: state names and codes, big cities, "Washington, D.C." vs. Washington state, and "CA" meaning Canada next to a Canadian city | Real location text came in 2,231 different forms. | `jobmatcher/location.py` |
| 19 | Requirement lines: bullets under a "Requirements" heading, otherwise sentences | Same, plus **a second word list that rejects look-alike headings** ("In-office *requirement* statement", "Benefits", "What you'll do") and a fallback to other bullets | Built from a survey of every heading above a bullet list in 11,098 real postings. | `jobmatcher/text.py` |
| 20 | (not planned) | **"Try a sample resume"**, using three fictional resumes | Lets anyone test the app without sharing a real resume. | `data/samples/`, `app.py` |
| 21 | The Interface gets results from the Matcher | A small **search service** joins the Resume Reader, model, Store and Matcher, and **loads the model once when the app starts** | The first search had taken about 40 seconds. Searches now take under 4 seconds, which meets the Part 2 goal of 5. | `jobmatcher/search.py` |

## Decisions still open

- **Thin "Partial" matches:** a job with 2 requirements and 1 covered shows as "Partial 50%". Possible fix: require at least 2 covered lines for Partial.
- **Work-authorization tag** ("no visa sponsorship", "US citizens only"): planned, and important for international students.
- **Users adding their own companies:** planned.

## Project 2 (2026-12-14): refactor for quality

No behaviour changed: the same jobs, scores and top 5. What changed is the structure. See [REFACTORING.md](REFACTORING.md) for the before-and-after code.

| # | Before (Project 1) | After (Project 2) | Principle |
| --- | --- | --- | --- |
| P2-1 | `SearchService` created a SQLite `JobStore`, the MiniLM `Embedder` and the pypdf reader itself | It receives a `JobReader` factory, an `EmbeddingModel` and a `ResumeReader`; `jobmatcher/wiring.py` chooses the real ones | Dependency Inversion |
| P2-2 | `collector.py` had a hard-coded dict of lambdas; `postings.py` had a fixed list of source names | Each board is a `JobSource` subclass; `collect()` works with any of them | Open/Closed |
| P2-3 | One `JobStore` class with read and write methods, used everywhere | `JobReader` for the search, `JobWriter` for the daily update; `JobStore` implements both | Interface Segregation |
| P2-4 | Tests used fakes informally | `tests/mocks.py` with mock implementations of every interface; 32 new tests (279 in total) | Liskov Substitution, testability |
| P2-5 | Unpinned `requirements.txt`; no container; tests run by hand | Pinned versions, a `Dockerfile` (CPU PyTorch, model downloaded at build time), and GitHub Actions running the tests on every push | n/a |
| P2-6 | Diagrams in `docs/architecture.md` only | UML class and sequence diagrams in `docs/uml/` (Mermaid source, PNG and SVG) | n/a |
