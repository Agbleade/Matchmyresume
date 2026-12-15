"""Resume Reader (module 4): a PDF in, the resume's lines out.

Steps (design, Part 6):
a. File check: must be a PDF, at most 5 MB.
b. Text extraction with pypdf.
c. Text check: under 50 words almost always means a scanned page (an image
   with no text inside), so stop with a message instead of matching nothing.
d. Split into lines: one per bullet or line, skill lists split into single
   skills, broken lines joined, headings dropped.
e. Contact details (email, phone, links, street address, the name line) are
   removed before anything else sees the text.

The resume is never written to disk: it lives in memory for one search.
Embedding the lines is the caller's job (search.py), using the same model as
the jobs.
"""

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from jobmatcher.interfaces import ResumeReader

MAX_BYTES = 5 * 1024 * 1024
MIN_WORDS = 50


class ResumeError(Exception):
    """A resume that can't be used. `kind` is for code; the message is for the user."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind


MESSAGES = {
    "not_pdf": "Please upload your resume as a PDF.",
    "too_big": "This file is over 5 MB. Please upload a smaller PDF.",
    "unreadable": "This PDF couldn't be opened. Try saving it again from Word or Google Docs.",
    "encrypted": "This PDF is password-protected. Please upload a copy without a password.",
    "no_text": (
        "This looks like a scanned resume: the PDF holds a picture of the page, not text. "
        "Please export it as a PDF from Word or Google Docs."
    ),
}

EMAIL = re.compile(r"\S+@\S+\.\w+")
PHONE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
LINK = re.compile(r"https?://\S+|www\.\S+|linkedin\.com\S*|github\.com\S*", re.IGNORECASE)
ADDRESS = re.compile(r"\b\d{1,6}\s+\w+(?:\s\w+){0,3}\s(?:st|street|ave|avenue|rd|road|blvd|dr|drive|ln|lane|way|ct|court)\b", re.IGNORECASE)
ZIP = re.compile(r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b")
BULLET = re.compile(r"^\s*(?:[•●▪◦■\-–*·]|\d+\.)\s+")
HEADING = re.compile(
    r"^(?:education|experience|work experience|professional experience|skills|technical skills|"
    r"projects|summary|profile|objective|certifications|activities|leadership|awards|"
    r"honors|interests|languages|coursework|relevant coursework|volunteer(?: experience)?)\s*:?$",
    re.IGNORECASE,
)


def read_resume(data: bytes) -> list[str]:
    """Return the resume's lines, or raise ResumeError with a message for the user."""
    if not data or not data.lstrip().startswith(b"%PDF"):
        raise ResumeError("not_pdf", MESSAGES["not_pdf"])
    if len(data) > MAX_BYTES:
        raise ResumeError("too_big", MESSAGES["too_big"])

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeError("encrypted", MESSAGES["encrypted"])
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except ResumeError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as error:
        raise ResumeError("unreadable", MESSAGES["unreadable"]) from error

    if len(text.split()) < MIN_WORDS:
        raise ResumeError("no_text", MESSAGES["no_text"])
    return split_lines(text)


def split_lines(text):
    raw = [line.strip() for line in text.splitlines()]
    raw = [line for line in raw if line]

    # e. The first line is almost always the name: drop it if it looks like one.
    if raw and looks_like_name(raw[0]):
        raw = raw[1:]

    lines = []  # (text, section) pairs
    section = ""
    for line in raw:
        if EMAIL.search(line) or PHONE.search(line) or LINK.search(line) or ADDRESS.search(line) or ZIP.search(line):
            continue  # contact details: not needed for matching, so never kept
        if HEADING.match(line):
            section = line.rstrip(":").strip().lower()
            continue
        is_new_item = bool(BULLET.match(line))
        line = BULLET.sub("", line).strip()
        # A line starting in lower case usually continues the one before it (PDF line wrap).
        if lines and not is_new_item and line[:1].islower():
            lines[-1] = (f"{lines[-1][0]} {line}", lines[-1][1])
        else:
            lines.append((line, section))

    result = []
    for line, line_section in lines:
        result.extend(split_skill_list(line, in_skills_section="skill" in line_section))
    seen, unique = set(), []
    for line in result:
        # Keep one-letter skills only if they're a capital letter ("R", "C").
        if line.lower() not in seen and (len(line) > 1 or line.isupper()):
            seen.add(line.lower())
            unique.append(line)
    return unique


def looks_like_name(line):
    words = line.split()
    return 1 < len(words) <= 4 and not any(ch.isdigit() for ch in line) and all(w[:1].isupper() for w in words)


SKILL_LABEL = re.compile(
    r"^(?:skills|technical skills|languages|programming languages|tools|technologies|"
    r"frameworks|software|platforms|(?:relevant )?coursework|certifications)$",
    re.IGNORECASE,
)


def split_skill_list(line, in_skills_section=False):
    """'Languages: Python, SQL, React, Git' -> ['Python', 'SQL', 'React', 'Git'].

    Each skill alone best matches a short requirement ("Experience with Python":
    0.79 against "Python"); the whole list best matches a long multi-skill one
    ("Python or SQL, R; ... pandas": 0.69 against the list, 0.45 against "Python").
    The Matcher uses each requirement's best resume line, so both are kept.
    Only skill lists are split; "Sales Associate, Corner Market, Louisville, KY" stays whole.
    """
    label, colon, rest = line.partition(":")
    labelled = bool(colon) and bool(SKILL_LABEL.match(label.strip()))
    if not (labelled or in_skills_section):
        return [line]
    body = rest if labelled else line
    items = [item.strip() for item in re.split(r"[,;|]", body)]
    if len(items) >= 3 and all(item and len(item.split()) <= 4 for item in items):
        return items + [body.strip()]
    return [line]


class PdfResumeReader(ResumeReader):
    """ResumeReader for PDF files (the only format the app accepts)."""

    def read(self, data: bytes) -> list[str]:
        return read_resume(data)
