"""Reading a posting's location text: is it in the US, which states, is it remote?

Real location strings are messy (surveyed from 11,098 postings on 2026-11-15):
"New York, NY", "New York, New York, USA", "Betterment HQ - New York City",
"Menlo Park, CA; New York, NY", "Remote - USA", "Remote, Canada; Remote, United
States", "Hybrid", "BLANK,BLANK,Multiple Locations".

Rules (design, Part 8):
- A job is "us" if any of its locations is in the US, "non_us" if every location
  is clearly elsewhere, and "unknown" if we can't tell ("Hybrid", "Remote", "N/A").
  The Processor drops "non_us" jobs. "unknown" jobs are kept but only shown when
  the user's location filter is off, since we can't promise they're in a state.
- Remote jobs always pass the location filter (if they're US jobs).
"""

import re
from dataclasses import dataclass, field

STATES = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas", "CA": "california",
    "CO": "colorado", "CT": "connecticut", "DE": "delaware", "DC": "district of columbia",
    "FL": "florida", "GA": "georgia", "HI": "hawaii", "ID": "idaho", "IL": "illinois",
    "IN": "indiana", "IA": "iowa", "KS": "kansas", "KY": "kentucky", "LA": "louisiana",
    "ME": "maine", "MD": "maryland", "MA": "massachusetts", "MI": "michigan", "MN": "minnesota",
    "MS": "mississippi", "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada",
    "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma", "OR": "oregon",
    "PA": "pennsylvania", "RI": "rhode island", "SC": "south carolina", "SD": "south dakota",
    "TN": "tennessee", "TX": "texas", "UT": "utah", "VT": "vermont", "VA": "virginia",
    "WA": "washington", "WV": "west virginia", "WI": "wisconsin", "WY": "wyoming",
}

# Big US cities that often appear without a state ("San Francisco", "Chicago").
CITIES = {
    "new york city": "NY", "nyc": "NY", "brooklyn": "NY", "manhattan": "NY",
    "san francisco": "CA", "bay area": "CA", "los angeles": "CA", "san diego": "CA",
    "san jose": "CA", "mountain view": "CA", "palo alto": "CA", "menlo park": "CA",
    "san mateo": "CA", "foster city": "CA", "seattle": "WA", "bellevue": "WA",
    "boston": "MA", "chicago": "IL", "austin": "TX", "dallas": "TX", "houston": "TX",
    "denver": "CO", "atlanta": "GA", "miami": "FL", "philadelphia": "PA",
    "pittsburgh": "PA", "phoenix": "AZ", "salt lake city": "UT", "nashville": "TN",
    "portland": "OR",
}

# "US" must be upper case, so the word "us" ("Join us") doesn't count.
US_COUNTRY = re.compile(r"(?i:united states|\busa\b)|\bUS\b|\bU\.S\.")
DC = re.compile(r"washington,?\s*d\.?\s?c\b|district of columbia", re.IGNORECASE)

# Places that mean "not the US". Checked only when no US sign was found.
ELSEWHERE = re.compile(
    r"canada|india|united kingdom|\buk\b|england|ireland|singapore|japan|germany|france|"
    r"netherlands|australia|mexico|brazil|poland|serbia|italy|spain|sweden|china|"
    r"philippines|korea|israel|switzerland|denmark|norway|finland|portugal|argentina|"
    r"colombia|chile|costa rica|romania|czech|austria|belgium|estonia|lithuania|"
    r"latvia|hungary|greece|turkey|egypt|nigeria|kenya|south africa|uae|dubai|"
    r"saudi|taiwan|hong kong|vietnam|thailand|indonesia|malaysia|new zealand|"
    r"emea|apac|latam|europe|asia|"
    r"london|dublin|toronto|vancouver|montreal|ontario|quebec|british columbia|"
    r"bengaluru|bangalore|gurugram|gurgaon|hyderabad|chennai|pune|mumbai|delhi|noida|"
    r"tokyo|stockholm|warsaw|krakow|sydney|melbourne|paris|berlin|munich|amsterdam|"
    r"milan|madrid|barcelona|lisbon|belgrade|zurich|tel aviv|seoul|shanghai|beijing|"
    r"manila|sao paulo|são paulo|cdmx|bogota|buenos aires|"
    r"wales|scotland|northern ireland|cardiff|swansea|edinburgh|glasgow|manchester|belfast|"
    r"iceland|reykjav|luxembourg|brussels|bucharest|slovenia|ljubljana|cambodia|phnom penh|"
    r"kuala lumpur|prague|vienna|budapest|athens|copenhagen|oslo|helsinki|tallinn|vilnius|riga",
    re.IGNORECASE,
)

# "Toronto, ON, CA": here CA is Canada's country code, not California.
CANADA = re.compile(r"(?i:toronto|montreal|ontario|quebec|british columbia|vancouver(?!,\s*wa))|\b(?:ON|BC|AB|QC|NS|MB|SK)\b")
CALIFORNIA = re.compile(r"california|" + "|".join(city for city, code in CITIES.items() if code == "CA"), re.IGNORECASE)

REMOTE = re.compile(r"\bremote\b|distributed|work from home|\bwfh\b|anywhere", re.IGNORECASE)

# Two-letter state codes only count after a comma or space and at the end of a
# part ("Austin, TX", "Hanover MD", "Cary,North Carolina"), so words like "IN"
# or "OR" in the middle of a sentence don't count.
STATE_CODE = re.compile(r"(?:,|\s)\s*(" + "|".join(STATES) + r")\b(?=\s*(?:[,;•|()\-]|$|usa?\b|united))")
STATE_NAME = re.compile(r"\b(" + "|".join(STATES.values()) + r")\b", re.IGNORECASE)
NAME_TO_CODE = {name: code for code, name in STATES.items()}


@dataclass
class LocationInfo:
    us: str  # "us", "non_us" or "unknown"
    remote: bool
    states: set[str] = field(default_factory=set)  # two-letter codes, e.g. {"NY", "CA"}


def read_location(text):
    """Classify one location string. Returns (us, states, remote)."""
    text = text or ""
    lowered = text.lower()
    states = set(STATE_CODE.findall(text))
    if "CA" in states and CANADA.search(text) and not CALIFORNIA.search(text):
        states.discard("CA")
    in_dc = bool(DC.search(text))
    if in_dc:
        states.add("DC")
    for name in STATE_NAME.findall(lowered):
        # In "Washington, D.C." the word "Washington" means the city, not the state.
        if not (in_dc and name == "washington"):
            states.add(NAME_TO_CODE[name])
    for city, code in CITIES.items():
        if city in lowered:
            states.add(code)

    if states or US_COUNTRY.search(text):
        us = "us"
    elif ELSEWHERE.search(text):
        us = "non_us"
    else:
        us = "unknown"
    return us, states, bool(REMOTE.search(text))


def classify(locations, remote_flag=None):
    """Combine every location of a job into one LocationInfo.

    `remote_flag` is the source's own answer (Lever's workplaceType); None means
    the source didn't say, so we look for "remote" in the location text.
    """
    verdicts, states, remote_in_text = [], set(), False
    for text in locations:
        us, found_states, remote = read_location(text)
        verdicts.append(us)
        states |= found_states
        remote_in_text = remote_in_text or remote

    if "us" in verdicts:
        us = "us"
    elif verdicts and all(v == "non_us" for v in verdicts):
        us = "non_us"
    else:
        us = "unknown"

    remote = remote_flag if remote_flag is not None else remote_in_text
    # A Lever "remote" job located only in, say, Canada is still not a US job.
    return LocationInfo(us=us, remote=bool(remote), states=states)
