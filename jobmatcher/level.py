"""Is a job entry level? Does it ask for a degree or licence?

Level (design, Part 1, plus the experience cut-off decided in the build):
- "excluded": a senior title (Senior, Staff, Principal, Lead, Manager, ...) or
  the posting requires MAX_ENTRY_YEARS or more years of experience.
- "entry": an entry-level signal ("New Grad", "Junior", "Early Career",
  "Engineer I", "0-2 years", "recent graduate", ...).
- "not_stated": neither. Kept, and tagged "level not stated" for the user.

Experience is read as the smallest number of years the posting asks for, so
"2+ years required, 5+ preferred" counts as 2. A years phrase only counts when
"experience" is near it, so "must be 18 years or older" is not experience.

Education: "required", "preferred" (including "or equivalent experience"), or
None when the requirements don't mention a degree or licence.
"""

import re

# Requiring this many years or more means the job isn't entry level.
# Chosen during the build (2026-11-15): 0-2 years still hires new graduates;
# 3+ usually means real work history. One line to change if you decide otherwise.
MAX_ENTRY_YEARS = 3

SENIOR_TITLE = re.compile(
    r"\b(?:senior|sr\.?|staff|principal|lead|leader|manager|director|head of|vp|"
    r"vice president|chief|architect|partner|counsel|attorney|fellow)\b",
    re.IGNORECASE,
)
# Level III and up ("Software Engineer III") is never entry level; level II stays "not stated".
ALWAYS_SENIOR = re.compile(
    r"(?i:\b(?:senior|sr\.?|staff|principal|director|vp|vice president|chief)\b)|\b(?:III|IV|V)\b"
)
# Titles that are entry level even though they contain "manager" or "lead".
STRONG_ENTRY_TITLE = re.compile(
    r"new grad|early career|\bintern(?:ship)?\b|apprentice|junior|\bjr\.?\b|"
    r"associate product manager|assistant (?:store )?manager|graduate (?:program|scheme)|rotational",
    re.IGNORECASE,
)
ENTRY_TITLE = re.compile(
    r"new grad|graduate|entry[- ]level|junior|\bjr\.?\b|early career|apprentice|"
    r"\bassociate\b|\bcampus\b|\buniversity\b|rotational|\bintern(?:ship)?\b|"
    r"\b(?:i|1)\b\s*(?:$|[,(\-–—|])",
    re.IGNORECASE,
)
ENTRY_TEXT = re.compile(
    r"entry[- ]level|new grad|recent(?:ly)? grad|early[- ]career|no (?:prior )?experience (?:is )?(?:required|necessary|needed)|"
    r"\b0\s*(?:-|–|to)\s*[12]\s*(?:\+\s*)?years?",
    re.IGNORECASE,
)
INTERNSHIP = re.compile(r"\bintern(?:ship)?s?\b|co-op", re.IGNORECASE)

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15,
}
NUMBER = r"(\d{1,2}|" + "|".join(NUMBER_WORDS) + r")"
YEARS = re.compile(
    NUMBER + r"\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:\(\s*\d+\s*\)\s*)?(?:years?|yrs?)\b",
    re.IGNORECASE,
)
NOT_EXPERIENCE = re.compile(r"of age|or older|years old|\bage\b|graduat", re.IGNORECASE)

# Abbreviations only count in degree-like forms, so "MS Excel" isn't a master's degree.
DEGREE = re.compile(
    r"(?i:\b(?:degree|bachelor|master'?s|ph\.?d|doctorate|mba|j\.?d\.?|"
    r"licen[sc]e[ds]?|diploma|ged)\b)|"
    r"\b[BM]\.[SA]\.|\b(?:BS|BA|MS)\s*(?:/|or\b|in\b|degree)|/\s*(?:BS|BA|MS)\b"
)
DEGREE_PREFERRED = re.compile(
    r"prefer|nice to have|bonus|a plus|plus\b|desired|ideal|or equivalent|equivalent (?:practical )?experience",
    re.IGNORECASE,
)


# Requirement lines that don't count in the match score (design, Part 1: education
# is shown as a tag and doesn't change ranking). The model measures topic, not
# whether a requirement is met: in real searches "High school diploma" "covered"
# "graduate with a Master's or PhD" (0.52), and an internship line "covered"
# "Available during Summer 2027" (0.58). These lines still feed the education tag.
NOT_SCORED = re.compile(
    DEGREE.pattern + r"|"
    r"(?i:graduat|currently (?:enrolled|pursuing)|enrolled in|pursuing an? (?:degree|bachelor|master|undergraduate)|"
    r"available (?:to start|during|for|to work)|start date|\b(?:summer|fall|spring|winter|autumn) 20\d\d\b|"
    r"authori[sz]ed to work|work authori[sz]ation|sponsorship|relocat)"
)


def is_scored(line):
    """False for degree, enrollment, graduation-date and availability lines."""
    return not NOT_SCORED.search(line)


def min_years_required(texts):
    """The smallest years-of-experience number in the texts, or None if none is asked for."""
    found = []
    for text in texts:
        for match in YEARS.finditer(text):
            window = text[max(0, match.start() - 60): match.end() + 60]
            if "experience" not in window.lower() or NOT_EXPERIENCE.search(window):
                continue
            number = match.group(1).lower()
            found.append(NUMBER_WORDS.get(number) or int(number))
    return min(found) if found else None


def classify_level(title, requirement_lines, description_text):
    """Return (level, min_years, internship)."""
    min_years = min_years_required(list(requirement_lines) + [description_text])
    internship = bool(INTERNSHIP.search(title))
    if ALWAYS_SENIOR.search(title):
        return "excluded", min_years, internship
    if SENIOR_TITLE.search(title) and not STRONG_ENTRY_TITLE.search(title):
        return "excluded", min_years, internship
    if min_years is not None and min_years >= MAX_ENTRY_YEARS:
        return "excluded", min_years, internship
    if ENTRY_TITLE.search(title) or STRONG_ENTRY_TITLE.search(title) or ENTRY_TEXT.search(description_text):
        return "entry", min_years, internship
    if min_years is not None:  # asks for 0-2 years: an entry-level amount
        return "entry", min_years, internship
    return "not_stated", min_years, internship


def classify_education(requirement_lines):
    """'required', 'preferred' or None, from the lines that mention a degree or licence."""
    verdicts = set()
    for line in requirement_lines:
        if DEGREE.search(line):
            verdicts.add("preferred" if DEGREE_PREFERRED.search(line) else "required")
    if "required" in verdicts:
        return "required"
    return "preferred" if verdicts else None
