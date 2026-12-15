"""The raw-posting format: the contract between the Job Collector and the Job Processor.

Every source adapter (Greenhouse, Lever) converts what its API returns
into a RawPosting. The Processor only ever sees RawPostings, so it never needs
to know which source a job came from. Adding a new source means writing one new
adapter that produces RawPostings; nothing downstream changes.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Optional

class InvalidPosting(ValueError):
    """Raised when an adapter tries to build a posting that is missing something required.

    Adapters catch this, log it, and skip the job (Part 7: "posting with no ID
    or description: skipped and logged").
    """


@dataclass
class RawPosting:
    # Required: a posting without these can't be matched, shown, or deduplicated.
    source: str  # which JobSource produced it, e.g. "greenhouse" or "lever"
    source_id: str  # the job's ID inside that source; (source, source_id) is unique
    title: str
    company: str
    url: str  # link to the original posting, so the user can apply
    description_html: str  # the full posting as the source sent it

    # Optional: sources differ in what they provide.
    locations: list[str] = field(default_factory=list)  # a job can list several cities
    remote: Optional[bool] = None  # None = the source didn't say; the Processor decides
    requirement_lines: list[str] = field(default_factory=list)  # empty = Processor extracts
    posted_at: Optional[datetime] = None

    def __post_init__(self):
        # Any source name is allowed (Open/Closed, Project 2): a new JobSource must
        # not need an edit here. Project 1 checked against a fixed list.
        if not isinstance(self.source, str) or not self.source.strip():
            raise InvalidPosting("posting has no source")

        # Strip stray whitespace first, so "   " counts as missing.
        for name in ("source_id", "title", "company", "url", "description_html"):
            value = getattr(self, name)
            value = value.strip() if isinstance(value, str) else ""
            if not value:
                raise InvalidPosting(f"{self.source} posting is missing {name}")
            setattr(self, name, value)

        # Drop empty entries a source may send, such as [""] for locations.
        self.locations = [loc.strip() for loc in self.locations if loc and loc.strip()]
        self.requirement_lines = [
            line.strip() for line in self.requirement_lines if line and line.strip()
        ]

    @property
    def key(self) -> tuple[str, str]:
        """The identity the Processor uses to spot a job it has already stored."""
        return (self.source, self.source_id)

    def to_dict(self) -> dict:
        """Plain values only (the date as ISO text), so a posting can be saved as JSON."""
        data = asdict(self)
        data["posted_at"] = self.posted_at.isoformat() if self.posted_at else None
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "RawPosting":
        """The reverse of to_dict; runs the same validation as any new posting."""
        data = dict(data)
        if data.get("posted_at"):
            data["posted_at"] = datetime.fromisoformat(data["posted_at"])
        return cls(**data)
