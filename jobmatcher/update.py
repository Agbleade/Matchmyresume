"""The daily update: the first half of the architecture in one run.

    Collector -> Processor -> Job Store (with embeddings) -> clean-up

Run by the Task Scheduler each morning, or by the app when the stored jobs are
more than a day old.

If some companies fail, the jobs that were collected are still saved
("save what succeeded"). Jobs from the failed companies keep yesterday's copy,
and the 3-day clean-up removes them only if the failure lasts.

Usage:
    python -m jobmatcher.update                # collect live
    python -m jobmatcher.update --from-cache   # use data/cache/postings.jsonl (development)
"""

import json
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from jobmatcher.collector import DEFAULT_SOURCES, collect, load_companies
from jobmatcher.embedder import SentenceTransformerEmbedder
from jobmatcher.interfaces import EmbeddingModel, JobWriter
from jobmatcher.postings import RawPosting
from jobmatcher.processor import process
from jobmatcher.store import JobStore, utcnow

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "cache" / "postings.jsonl"
LOG_FILE = ROOT / "logs" / "update.log"

log = logging.getLogger(__name__)


@dataclass
class UpdateReport:
    collected: str
    processed: str
    new_lines: int
    removed: int
    total_jobs: int
    seconds: float

    def summary(self) -> str:
        return (
            f"Collected: {self.collected}\n"
            f"Processed: {self.processed}\n"
            f"Stored: {self.total_jobs} jobs ({self.new_lines} new requirement lines embedded, "
            f"{self.removed} old jobs removed) in {self.seconds:.0f} s"
        )


def run(store: JobWriter, embedder: EmbeddingModel, postings=None, companies=None, now=None, sources=DEFAULT_SOURCES):
    """One full update. Pass `postings` to skip collecting (tests, cached data).

    Depends only on the interfaces: any JobWriter, any EmbeddingModel, any JobSources.
    """
    started = time.time()
    now = now or utcnow()
    if postings is None:
        collection = collect(companies if companies is not None else load_companies(sources=sources), sources)
        postings, collected = collection.postings, collection.summary()
    else:
        collected = f"{len(postings)} postings given (not collected live)"
    log.info("Collected: %s", collected)

    processing = process(postings)
    log.info("Processed: %s", processing.summary())

    new_lines = store.save_jobs(processing.jobs, embedder, now=now)
    # A job collected today but rejected (say, a rule now sees it's outside the US)
    # goes at once, rather than lingering until the 3-day clean-up.
    rejected = {posting.key for posting in postings} - {job.key for job in processing.jobs}
    removed = store.remove_jobs(rejected) + store.cleanup(now=now)
    return UpdateReport(collected, processing.summary(), new_lines, removed, store.count_jobs(), time.time() - started)


def load_cache(path=CACHE):
    with open(path, encoding="utf-8") as file:
        return [RawPosting.from_dict(json.loads(line)) for line in file]


def main(argv):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler()],
    )
    for noisy in ("httpx", "sentence_transformers", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    postings = load_cache() if "--from-cache" in argv else None
    store = JobStore()
    try:
        report = run(store, SentenceTransformerEmbedder(), postings=postings)
    finally:
        store.close()
    print("\n" + report.summary())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
