"""Turning a posting's HTML into requirement lines: the unit the Matcher compares.

Strategy, best first:
1. "heading": bullets under headings that mean requirements ("Minimum
   Requirements", "You have:", "Who you are"), skipping headings that only look
   like it ("In-office requirement statement", "The Okta experience").
2. "bullets": no requirement heading found, so take bullets whose heading isn't
   clearly about something else (duties, benefits, pay, policies).
3. "sentences": no usable bullets, so split the text into sentences.

The heading word lists come from surveying the headings above every bullet list
in the 11,098 postings collected on 2026-11-15.
"""

import re

from bs4 import BeautifulSoup

# Words that mean "this section lists what the candidate needs".
REQUIREMENT_HEADING = re.compile(
    r"requir|qualif|you have|you bring|what you.ll bring|what we.?re looking for|"
    r"what we look|looking for|who you are|who you|about you|we prefer|bonus|"
    r"nice to have|stand out|ideal candidate|expertise|skills|experience|"
    r"you should apply if|must have|what you.ll need|technolog|what we value|desir",
    re.IGNORECASE,
)

# Words that override the list above: duties, benefits, pay, policies, culture.
NOT_REQUIREMENT_HEADING = re.compile(
    r"responsib|what you.ll do|what you will do|you will\b|impact|day in the life|"
    r"typical day|benefit|we offer|time off|compensat|\bpay\b|salary|perks|"
    r"accommodat|application|relocat|statement|equal opportunit|supports|"
    r"^the \w+ experience|about (?:us|the)|where you.ll be",
    re.IGNORECASE,
)

# lxml is a fast C parser; parsing was 70% of processing time with Python's own.
PARSER = "lxml"

HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "strong", "b", "div")
MAX_HEADING_LENGTH = 100  # longer text before a list is a paragraph, not a heading
MIN_WORDS = 3  # shorter lines carry too little meaning to match (design: drop under 3 words)
MAX_SENTENCE_WORDS = 60  # longer fallback "sentences" are usually run-together text


def is_requirement_heading(text):
    text = text or ""
    return bool(REQUIREMENT_HEADING.search(text)) and not NOT_REQUIREMENT_HEADING.search(text)


def is_other_heading(text):
    return bool(NOT_REQUIREMENT_HEADING.search(text or ""))


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def parse(html):
    """Parse once and pass the result around: building the tree is the slow part."""
    return BeautifulSoup(html or "", PARSER)


def html_to_text(html_or_soup):
    soup = html_or_soup if isinstance(html_or_soup, BeautifulSoup) else parse(html_or_soup)
    return clean(soup.get_text(" "))


def extract_requirement_lines(html_or_soup):
    """Return (lines, method) where method is "heading", "bullets", "sentences" or "none"."""
    soup = html_or_soup if isinstance(html_or_soup, BeautifulSoup) else parse(html_or_soup)
    under_requirements, under_unknown = [], []

    for bullet_list in soup.find_all(["ul", "ol"]):
        if bullet_list.find_parent(["ul", "ol"]):
            continue  # nested lists are read as part of their outer list
        heading = clean(heading_before(bullet_list))
        items = [clean(li.get_text(" ")) for li in bullet_list.find_all("li")]
        if is_requirement_heading(heading):
            under_requirements.extend(items)
        elif not is_other_heading(heading):
            under_unknown.extend(items)

    for method, candidates in (("heading", under_requirements), ("bullets", under_unknown)):
        lines = keep_meaningful(candidates)
        if lines:
            return lines, method

    sentences = re.split(r"(?<=[.!?])\s+", clean(soup.get_text(" ")))
    lines = keep_meaningful(s for s in sentences if len(s.split()) <= MAX_SENTENCE_WORDS)
    return (lines, "sentences") if lines else ([], "none")


def heading_before(bullet_list):
    """The nearest short heading-like text before a list ("" if there isn't one)."""
    heading = bullet_list.find_previous(
        lambda tag: tag.name in HEADING_TAGS
        and not tag.find(["li", "ul", "ol"])
        and tag.get_text(strip=True)
    )
    if heading is None:
        return ""
    text = heading.get_text(" ", strip=True)
    return text if len(text) <= MAX_HEADING_LENGTH else ""


def keep_meaningful(lines):
    """Drop lines under MIN_WORDS words and exact repeats, keeping the original order."""
    kept, seen = [], set()
    for line in lines:
        line = clean(line)
        if len(line.split()) >= MIN_WORDS and line.lower() not in seen:
            seen.add(line.lower())
            kept.append(line)
    return kept
