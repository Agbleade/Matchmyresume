# Job Matcher: Design Notes for Building

The design from CS325 Project 1A (submitted 2026-10-16), kept so we can build it. It has been updated with every decision made during the build (2026-11-10 to 2026-11-15). The README covers setup and use.

## What it does

A US entry-level job seeker uploads a PDF resume. The system ranks stored job postings by how many of each job's requirements the resume covers, by meaning rather than exact words, and shows the top 20.

## Data sources (changed 2026-11-10)

The first build step probed The Muse API, and the API turned out to be gone: the jobs address returned 404, the old address returned 403, and the developer docs now redirect to the About page. Adzuna and Jooble were rejected because their search results contain only a snippet of each description (~150 characters), with no requirement bullets to match on.

**Decision: depth over breadth.** "Good matching is one of the prime roles of my app." We use sources that return full postings:

| Source | Access | What it gives |
| --- | --- | --- |
| **Greenhouse job boards** | `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true`, no key | Full HTML descriptions with `<li>` bullets. The docs say: "Job Board data is publicly available, so authentication is not required for any GET endpoints." |
| **Lever job boards** | `GET https://api.lever.co/v0/postings/{site}?mode=json`, no key | Requirements already split into sections such as "What We Require". The docs say the API is "designed to help you create a job site". |
Both live tests on 2026-11-10 worked: Airbnb's board on Greenhouse returned 201 jobs, and Palantir's board on Lever returned 304.

**USAJOBS dropped (2026-11-11).** Most federal jobs are open only to US citizens and nationals, so for international students, the user among them, it would mostly show jobs they can't apply for. Dropping it also removes the only source that needed a key.

**Consequence:** Greenhouse and Lever work one company at a time, so the system keeps a **company list** (`companies` file: source and board token). Coverage equals the list, so the list is curated and grown over time. This is an accepted trade-off.

**Candidate feature:** users add companies they care about, so their dream company is never missed.

**Known gap:** Workday, used by many large non-tech employers, has no official public jobs API, so it is out. Revisit if one appears.

## Scope

- **In scope:**
  - US jobs, entry level, any industry (coverage limited by the company list)
  - English resumes, text PDFs only
  - Optional location filter (remote jobs always pass)
  - Tags: remote; level not stated; education required or preferred
- **Out of scope for now:**
  - Salary filter
  - Scanned PDFs (would need OCR)
  - Languages other than English, and jobs outside the US

## Two halves

1. **Daily preparation (6 AM, no user):** Task Scheduler → Job Collector (adapters: Greenhouse, Lever) → Job Processor → Job Store
2. **Search (user waiting):** User Interface → Resume Reader → Matcher → User Interface

## Modules

| # | Module | Job |
| --- | --- | --- |
| 1 | Job Collector | Has one **adapter** per source (Greenhouse, Lever). Each adapter calls its API and converts the answer into one common raw-posting format (`jobmatcher/postings.py`: source, source_id, title, company, url, description_html, locations, remote, requirement_lines, posted_at). Goes down the company list. The Processor keeps US jobs only. Retries 3 times with backoff on 500/503 or timeout; one failing company doesn't stop the others. |
| 2 | Job Processor | Strips HTML (BeautifulSoup), extracts requirement lines, tags, deduplicates, embeds each line, saves in one transaction. |
| 3 | Job Store | SQLite file `jobs.db`. |
| 4 | Resume Reader | Checks the file (PDF, under 5 MB), extracts text (pypdf), checks for at least 50 words, splits into lines, removes contact info, embeds. Never saves the resume. |
| 5 | Matcher | Loads jobs, applies the location filter, scores, ranks, labels, builds results. |
| 6 | User Interface | Local Streamlit page; turn off `gatherUsageStats`. |

### Job Processor details

- **Requirement lines:**
  - Use the source's own requirement lines when given (Lever's requirement sections).
  - Otherwise, use the bullets (`<li>`) under Requirements or Qualifications headings.
  - If there are no bullets, split the description into sentences instead.
  - Drop lines under 3 words.
- **Tags:**
  - **Remote:** the location or workplace type says remote.
  - **Level not stated:** no level is given. The ATS boards list all of a company's jobs, so this rule now does the entry-level filtering.
  - **Excluded:** "Senior", "Staff", "Principal", "Lead" or "Manager" in the title, or "5+ years" in the text.
  - **Education:** "degree" or "licence" near "required" or "preferred".
- **Duplicates:**
  - Same source and source_id: update the stored job.
  - Same title, company and location: keep the newest.

### Processor decisions made during the build (2026-11-15), for the user to review

| Decision | Rule | Where |
| --- | --- | --- |
| **Experience cut-off** (left open by the user, so I used my lean) | Requiring 3+ years excludes a job; 0–2 years counts as entry. The smallest number in the posting counts ("2+ required, 5+ preferred" means 2). Years phrases count only near "experience", and not "of age" or "older". | `MAX_ENTRY_YEARS` in `jobmatcher/level.py` |
| Strong entry titles | "Associate Product Manager", "Assistant Store Manager", "New Grad", "Intern" and "Junior" are entry level even though they contain "Manager" or "Lead". | `level.py` |
| Level numbers | Level III and up is excluded. Level II stays "not stated". | `level.py` |
| Internships | Kept and flagged `internship`, because students are among the users. | `level.py` |
| Education words | Degree abbreviations count only in degree-like forms (so "MS Excel" doesn't count). Certifications don't count as education. A driver's or professional licence counts as "required". | `level.py` |
| Location | A job is US if any of its locations is in the US. "Hybrid", "Remote" and "N/A" alone are "unknown": kept, but shown only when the location filter is off. | `jobmatcher/location.py` |

First full run, on 11,098 postings: **2,526 jobs kept** (1,522 entry and 1,004 level not stated). Dropped: 5,370 not entry level, 3,180 outside the US and 22 reposts. Processing takes about 57 seconds.

## Data (SQLite)

- **jobs:** id, title, company, location, remote, level_stated, education_tag, link, posted_date, last_seen
- **requirements:** job_id, line_text, embedding (384 float32 values as bytes)
- **Cleanup:**
  - Delete jobs not seen for 3 days.
  - ~~Delete jobs posted more than 60 days ago.~~ **Dropped 2026-11-15.** On the first real run this rule deleted 1,715 of 2,526 jobs. Company boards keep many roles open for months, and a job still on its board is still open. The 3-day rule already removes closed jobs.
- **As built:** `jobs` table plus a `lines` table with **one embedding per unique requirement text** (8,308 unique lines across 2,526 jobs, about a third of the total), linked through `job_lines`. Each morning only new lines need the model.
- **Model:** loaded from the local copy, with no network access, after the first download.
- **Stale data:** if the data is more than 1 day old when the app opens, run the Collector first.

## Matching

- **Model:** `sentence-transformers/all-MiniLM-L6-v2`. It gives 384 numbers per line, reads at most 256 word pieces, runs locally, and is about 90 MB.
- **Covered:** a requirement counts as covered if `max cosine(requirement, any resume line) >= 0.5`.
### Scoring: the middle path (decided 2026-11-02)

1. **Score:** `covered / total requirements`.
2. **Labels:**

   | Score | Label |
   | --- | --- |
   | 60% and above | Strong, but only if the job has at least 3 requirement lines |
   | 40–59% | Partial |
   | 1–39% | Low |
   | 0% | Hidden |

   A job with 1 or 2 requirement lines can be labelled Partial at most, whatever its score.
3. **Sorting:**
   1. By label: Strong first, then Partial, then Low.
   2. Within a label, by score.
   3. When the score is tied, by the average similarity of the covered requirements.

   Rule 3 is what makes the cap in rule 2 actually change the ranking.

- **Results:** keep the top 20. Each card shows the label, "You meet X of Y requirements", and the missing requirements. The average similarity is never shown.
- The 0.5, 60, 40 and 3-line values are starting values, to be tuned on real resumes.

**Why this path:** the user's reason: "I would take the middle path at this stage, maybe some tradeoffs may come along the way but not yet." It keeps the simple "X of Y" explanation and the Part 1 labels, and it stops short, vague postings from outranking detailed good fits.

**Known weakness:** a borderline match (0.51) still counts the same as a strong one (0.95), except when breaking ties.

**Revisit if** testing shows borderline matches causing bad rankings. Then switch to a weighted score: `sum of similarities of covered requirements / total requirements`. The labels would need retuning, and the card would still show "X of Y".

Examples checked:

| Job | Requirements | Covered | Score | Label | Rank |
| --- | --- | --- | --- | --- | --- |
| A | 2 | 2 at 0.55 | 100% | Partial (capped) | 2nd |
| B | 4 | 3 at 0.9 | 75% | Strong | 1st |
| E | 5 | 3 | 60% | Strong | 1st |
| F | 2 | 2 | 100% | Partial (capped) | 2nd |

### Matching findings from real searches (2026-11-15)

These came from running three fictional sample resumes (`data/samples/`: CS new grad, retail associate, data analyst) against 2,515 real jobs.

| Finding | Evidence | What was done |
| --- | --- | --- |
| **Threshold stays at 0.5.** | Real similarities are lower than our lesson's made-up ones: JS↔"Built websites with JS" 0.67, SQL↔"Python and SQL" 0.62. But false matches such as "Research Assistant"↔"pursuing a PhD" sit at 0.40–0.53, so lowering the threshold would let them through. | Kept 0.5 (`THRESHOLD` in `matcher.py`). |
| **Single skills miss long multi-skill requirement lines.** | "Python" vs "Experience coding in Python or SQL, R; …pandas" scored 0.45 (missed). The whole skills line scored 0.69. | The Resume Reader keeps each skill **and** the whole skills line. The Matcher uses each requirement's best line. |
| **The model matches topic, not whether a requirement is met.** | "High school diploma" "covered" "graduate with a Master's or PhD" (0.52), and an internship line "covered" "Available during Summer 2027" (0.58). | Degree, enrollment, graduation-date and availability lines feed the **education tag only** and don't count in the score. This follows Part 1: education is a tag, not a ranking factor. |
| **The same job posted in many towns filled the results.** | The retail resume's top 6 were one Gopuff job in 6 California towns. | The same company with the same requirement lines is shown once, with "+N other locations". |
| **Rule fixes waited 3 days to apply.** | A UK job stayed in the store after the location rule learned "Wales". | A job collected today but rejected by the Processor is removed from the store at once. |

**Still open for tuning:** a job with only 2 scored lines and 1 covered gets "Partial 50%" on thin evidence (for example, "Systems PhD – Software Engineer" for the retail resume). Revisit, for example by requiring at least 2 covered lines for Partial, if it shows up often.

## Build status (2026-11-15): all six modules built and working

| Module | Code | Checked against real data |
| --- | --- | --- |
| 1. Job Collector | `collector.py`, `sources/` | 63 companies, 11,097 postings, 0 failed (live run, 77 s) |
| 2. Job Processor | `processor.py`, `text.py`, `location.py`, `level.py` | 2,515 jobs kept |
| 3. Job Store | `store.py`, `embedder.py` | Live daily update about 3.7 minutes; only 167 new lines needed the model |
| 4. Resume Reader | `resume.py` | 3 sample resumes; contact details removed |
| 5. Matcher | `matcher.py`, `search.py` | Under 4 s per search, which meets the Part 2 goal of 5 s |
| 6. User Interface | `app.py` | Tested in the browser, with and without the state filter |

The tests are listed in the README.

**For the user to review:** the build-time decisions are in the two tables above. They are the 3-year experience cut-off, dropping the 60-day rule, keeping the threshold at 0.5, education lines not scored, and grouping repeated postings. Each one is a single named setting or rule.

**Before building (done):**
- ~~Company list~~: 63 companies, in `data/companies.csv`.
- ~~Experience cut-off~~: 3+ years excludes, and it is open for the user to change.
- ~~Test resumes~~: 3 fictional samples, in `data/samples/`.

## Later

- Users adding their own companies (candidate feature).
- **Work-authorization tag** (deferred by the user on 2026-11-11). Detect phrases such as "without sponsorship", "unable to sponsor visas", "US citizenship required" or "security clearance", tag the job "No sponsorship" or "US citizens only", and let users hide those jobs, like the location filter. This matters for international students.
- USAJOBS, only if the users include many US citizens. Every job would need a "US citizens only" tag.
- Add a source with an official full-text API if one appears (for example, Workday or The Muse returning). Only a new Collector adapter is needed.
- Add OCR for scanned PDFs.
