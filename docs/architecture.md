# Architecture Diagrams (as built)

These diagrams show the system as built for Project 1B. Changes from the Project 1A drawings are listed in [CHANGELOG.md](../CHANGELOG.md). GitHub draws the diagrams below from text (Mermaid).

- **Level 1:** the whole system.
- **Level 2:** inside each module.
- **Level 3:** the exact function calls of one search and one daily update.

---

## Level 1: the whole system

Two halves that never run at the same time. Everything inside the dashed box runs on the user's laptop.

```mermaid
flowchart TB
    subgraph Outside["Outside the laptop"]
        direction LR
        GH["Greenhouse Job Board API<br/>(public, no key)"]
        LV["Lever Postings API<br/>(public, no key)"]
        HF["Hugging Face<br/>(model download, first run only)"]
    end

    subgraph Laptop["User's laptop"]
        direction TB
        subgraph Daily["Half 1: daily update (6 AM, nobody waiting)"]
            direction LR
            SCHED["Task Scheduler<br/>or 'Refresh jobs' button"]
            LIST[("companies.csv<br/>63 companies")]
            COL["1. Job Collector<br/>+ Greenhouse / Lever adapters"]
            PROC["2. Job Processor"]
        end
        MODEL["Embedding model<br/>all-MiniLM-L6-v2<br/>(shared by both halves)"]
        STORE[("3. Job Store<br/>SQLite jobs.db")]
        subgraph Search["Half 2: search (user waiting, under 4 s)"]
            direction LR
            UI["6. User Interface<br/>Streamlit app.py"]
            RR["4. Resume Reader"]
            MATCH["5. Matcher<br/>(via search service)"]
        end
    end

    USER(("Job seeker"))

    SCHED -- "run now" --> COL
    LIST -- "source, board token, name" --> COL
    COL -- "GET one company's jobs" --> GH
    COL -- "GET one company's postings" --> LV
    GH -- "JSON jobs (full HTML)" --> COL
    LV -- "JSON postings (with sections)" --> COL
    COL -- "RawPostings" --> PROC
    PROC -- "requirement lines" --> MODEL
    MODEL -- "384 numbers per line" --> PROC
    PROC -- "ProcessedJobs + embeddings" --> STORE
    HF -. "model files (once)" .-> MODEL

    USER -- "resume PDF, state, how many" --> UI
    UI -- "PDF bytes" --> RR
    RR -- "resume lines" --> MODEL
    MODEL -- "resume embeddings" --> MATCH
    RR -- "error message (scan, not a PDF…)" --> UI
    STORE -- "jobs + line embeddings" --> MATCH
    UI -- "state filter, top N" --> MATCH
    MATCH -- "top matches + reasons" --> UI
    UI -- "results page" --> USER
```

**What changed from 1A at this level:**
- The Muse is replaced by Greenhouse and Lever.
- A company list is added.
- The Collector has one adapter per source.
- A search service sits between the Interface and the Matcher (`jobmatcher/search.py`).

---

## Level 2: inside each module

### Job Collector (`collector.py`, `sources/`)

```mermaid
flowchart TD
    A["load_companies()<br/>read companies.csv, skip bad or repeated rows"] --> B{"for each company"}
    B --> C["ADAPTERS[source]"]
    C -->|greenhouse| D["greenhouse.fetch_company(token)"]
    C -->|lever| E["lever.fetch_company(token, name)"]
    D --> F["http.get_json()<br/>retry 500/502/503/504 and timeouts<br/>after 5 s, 10 s, 20 s; fail at once on 403/404"]
    E --> F
    F -->|JSON| G["to_posting(): map the source's fields<br/>to one RawPosting"]
    G -->|InvalidPosting| H["log and skip this job"]
    G -->|valid| I["report.postings"]
    F -->|SourceError| J["report.failed[company]<br/>and carry on with the next company"]
    I --> B
    J --> B
```

- **Error handling:** one bad job is skipped; one bad company is recorded as failed. Neither stops the run.
- **Greenhouse specifics:** the description arrives HTML-escaped, so the adapter unescapes it.
- **Lever specifics:** it keeps only the sections whose heading means requirements (the shared rule in `text.py`), and it rebuilds the full description from all the sections.

### Job Processor (`processor.py`)

```mermaid
flowchart TD
    A["RawPosting"] --> B["location.classify()<br/>us / non_us / unknown, states, remote"]
    B -->|non_us| X1["dropped: outside_us"]
    B --> C["parse the HTML once (lxml)"]
    C --> D{"source gave requirement lines?<br/>(Lever)"}
    D -->|yes| E["use them"]
    D -->|no| F["text.extract_requirement_lines()<br/>1. bullets under requirement headings<br/>2. other bullets  3. sentences"]
    E --> G["level.classify_level()<br/>senior title or 3+ years: excluded"]
    F --> G
    G -->|excluded| X2["dropped: not_entry_level"]
    G --> H["level.is_scored()<br/>degree, graduation and availability lines<br/>go to the education tag, not the score"]
    H -->|none left| X3["dropped: no_requirement_lines"]
    H --> I["ProcessedJob<br/>+ classify_education()"]
    I --> J["remove_duplicates()<br/>same ID, or same title + company + places;<br/>the newest copy wins"]
```

### Job Store and the daily update (`update.py`, `store.py`, `embedder.py`)

```mermaid
flowchart TD
    A["update.run()"] --> B["collect()"] --> C["process()"]
    C --> D["store.save_jobs() in ONE transaction"]
    D --> E["_embed_new_lines()<br/>only texts not already in the lines table"]
    E --> F[("lines<br/>text, embedding")]
    D --> G[("jobs<br/>one row per job, last_seen = now")]
    D --> H[("job_lines<br/>job to its lines, in order")]
    C --> I["remove_jobs(collected today but rejected)"]
    A --> J["cleanup(): delete jobs not seen for 3 days,<br/>then lines no job uses"]
```

- **If the embedder or database fails mid-save:** the transaction rolls back and yesterday's jobs stay as they were.
- **If a company fails:** its jobs keep yesterday's copy, until the 3-day rule removes them.

### Resume Reader (`resume.py`)

```mermaid
flowchart TD
    A["PDF bytes (in memory only)"] --> B{"starts with %PDF and ≤ 5 MB?"}
    B -->|no| E1["ResumeError: not_pdf / too_big"]
    B -->|yes| C["pypdf: extract the text"]
    C -->|damaged or password| E2["ResumeError: unreadable / encrypted"]
    C --> D{"at least 50 words?"}
    D -->|no| E3["ResumeError: no_text<br/>'This looks like a scanned resume…'"]
    D -->|yes| F["split_lines()<br/>drop the name line and any line with email,<br/>phone, link or address; drop headings;<br/>join wrapped lines"]
    F --> G["split_skill_list()<br/>keep each skill AND the whole skills line"]
    G --> H["resume lines"]
```

### Matcher and search (`matcher.py`, `search.py`)

```mermaid
flowchart TD
    A["resume lines → embedder → resume vectors"] --> C
    B["stored jobs + line vectors<br/>(loaded once at startup)"] --> P["passes_location()<br/>the state or remote US; unknown only with no filter"]
    P --> C["similarities = job_vectors @ resume_vectors.T<br/>(one matrix product for every line)"]
    C --> D["for each job: the best resume line per requirement;<br/>covered if ≥ 0.5"]
    D --> E["label_for(): Strong 60%+ with ≥3 lines,<br/>Partial 40–59% or capped, Low 1–39%, 0% hidden"]
    E --> F["sort: label, then score, then average similarity"]
    F --> G["group_same_job(): one card per job,<br/>other locations listed"]
    G --> H["top N (default 5) → Interface"]
```

---

## Level 3: function calls for one search and one update

### One search: the user clicks "Find my matches"

```mermaid
sequenceDiagram
    actor U as Job seeker
    participant UI as app.py (Streamlit)
    participant S as SearchService (search.py)
    participant R as read_resume (resume.py)
    participant E as Embedder (embedder.py)
    participant M as match (matcher.py)

    Note over UI,S: At app start: get_service() → warm_up() loads the model and all jobs once
    U->>UI: PDF, state "CA", top 5
    UI->>S: search(pdf_bytes, state="CA", top_n=5)
    S->>R: read_resume(pdf_bytes)
    alt not a PDF, scan, damaged
        R-->>S: raise ResumeError(kind, message)
        S-->>UI: ResumeError
        UI-->>U: st.error(message), no matching runs
    else readable
        R-->>S: ["Ran the cash register…", "cash handling", …]
        S->>S: _load(), reload jobs only if the store changed
        S->>E: encode(resume lines)
        E-->>S: (n, 384) unit vectors
        S->>M: match(lines, vectors, jobs, job_vectors, "CA", 5)
        M-->>S: [Match(job, covered=3, total=3, label="Strong", covered_lines, missing_lines, other_postings), …]
        S-->>UI: SearchResult(matches, resume_lines, jobs_searched=953)
        UI-->>U: 5 result cards + "Why this job?" + "What we read from your resume"
    end
```

### One daily update: `python -m jobmatcher.update`

```mermaid
sequenceDiagram
    participant T as Task Scheduler
    participant UP as update.run()
    participant C as collect()
    participant A as adapter (greenhouse / lever)
    participant P as process()
    participant ST as JobStore
    participant E as Embedder

    T->>UP: run
    UP->>C: collect(load_companies())
    loop 63 companies, one at a time
        C->>A: fetch_company(token)
        A-->>C: [RawPosting, …] or raise SourceError (recorded, loop continues)
    end
    C-->>UP: CollectionReport(postings=11,097, failed={})
    UP->>P: process(postings)
    P-->>UP: ProcessingReport(jobs=2,515, dropped={not_entry_level, outside_us, repost})
    UP->>ST: save_jobs(jobs, embedder) in one transaction
    ST->>E: encode(only the new line texts)
    E-->>ST: vectors
    UP->>ST: remove_jobs(collected but rejected)
    UP->>ST: cleanup() (not seen for 3 days)
    UP-->>T: summary in logs/update.log
```
