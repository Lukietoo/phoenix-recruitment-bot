"""Filters: US-only, no advanced-degree-only roles, not too old.

`reject_reason(job)` returns None to keep a job, or a short reason string.
"""
import re
import time

import config
from good_companies import GOOD_COMPANIES, HEALTHCARE_COMPANIES
from sources import Job

US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL",
    "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT",
    "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI",
    "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC", "PR",
}

US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
    "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey",
    "new mexico", "new york", "north carolina", "north dakota", "ohio",
    "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina",
    "south dakota", "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west virginia", "wisconsin", "wyoming",
    "district of columbia", "washington dc", "washington d.c.", "puerto rico",
}

US_COUNTRY = {"united states", "united states of america", "usa", "us", "u.s.", "u.s.a."}

US_CITY_SHORTHAND = {
    "nyc", "sf", "la", "south sf", "bay area", "sf bay area", "silicon valley",
    "dc", "new york city", "san francisco", "los angeles", "san jose",
    "seattle", "boston", "chicago", "austin", "atlanta", "denver", "houston",
    "dallas", "miami", "philadelphia", "palo alto", "mountain view",
    "sunnyvale", "menlo park", "redmond", "pittsburgh", "san diego",
}

NON_US_REGIONS = {
    # countries
    "canada", "uk", "united kingdom", "england", "scotland", "ireland",
    "germany", "france", "spain", "italy", "netherlands", "belgium",
    "switzerland", "austria", "poland", "hungary", "czech republic", "czechia",
    "sweden", "norway", "denmark", "finland", "portugal", "greece", "romania",
    "israel", "india", "china", "hong kong", "taiwan", "japan", "korea",
    "south korea", "singapore", "malaysia", "philippines", "vietnam",
    "thailand", "indonesia", "australia", "new zealand", "mexico", "brazil",
    "argentina", "chile", "colombia", "uae", "united arab emirates",
    "saudi arabia", "qatar", "egypt", "south africa", "nigeria", "kenya",
    "turkey", "luxembourg", "estonia", "lithuania", "latvia", "ukraine",
    "serbia", "croatia", "bulgaria", "slovakia", "costa rica", "pakistan",
    # Canadian provinces
    "ontario", "quebec", "québec", "british columbia", "alberta", "manitoba",
    "saskatchewan", "nova scotia", "new brunswick", "newfoundland",
    "prince edward island",
}
_STATE_PREFIX = re.compile(r"^([A-Z]{2})(?:\s*-\s*|\s+)[A-Za-z]")   # "MI-Detroit"
_STATE_SUFFIX = re.compile(r"[-_]([A-Z]{2})$|\s(US)$")               # "...-OH", "SC US"
_REMOTE_NON_US = re.compile(r"\bremote in (?!usa\b|us\b|the us\b|united states\b)", re.I)


def location_is_us(location: str) -> bool:
    loc = location.strip()
    low = loc.lower()
    if not low:
        return False
    if re.search(r"\b(usa|united states)\b|\bu\.s\.", low) or re.search(r",\s*us$", low):
        return True
    if _REMOTE_NON_US.search(loc):
        return False
    parts = [p.strip() for p in re.split(r"[,;/]| - ", loc) if p.strip()]
    if any(p.lower() in NON_US_REGIONS for p in parts):
        return False
    if any(p in US_STATE_CODES for p in parts):
        return True
    # "Brisbane QLD" style -> state code as last word
    if parts and parts[-1].split()[-1] in US_STATE_CODES and len(parts[-1].split()) > 1:
        return True
    if any(p.lower() in US_STATE_NAMES or p.lower() in US_COUNTRY for p in parts):
        return True
    if any(p.lower() in US_CITY_SHORTHAND for p in parts):
        return True
    m = _STATE_PREFIX.match(loc) or _STATE_SUFFIX.search(loc)
    if m and (m.group(1) or m.group(2)) in US_STATE_CODES | {"US"}:
        return True
    return low in {"remote", "hybrid", "nationwide", "virtual", "online"}


_STATE_NAME_TO_CODE = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
    "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ",
    "new mexico": "NM", "new york": "NY", "north carolina": "NC",
    "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "district of columbia": "DC", "washington dc": "DC", "washington d.c.": "DC",
}
# City shorthands and big cities that are often written without a state.
_CITY_TO_STATE = {
    "nyc": "NY", "new york city": "NY", "manhattan": "NY", "brooklyn": "NY",
    "sf": "CA", "south sf": "CA", "bay area": "CA", "sf bay area": "CA",
    "silicon valley": "CA", "la": "CA", "san francisco": "CA",
    "los angeles": "CA", "san jose": "CA", "palo alto": "CA",
    "mountain view": "CA", "sunnyvale": "CA", "menlo park": "CA",
    "san diego": "CA", "seattle": "WA", "redmond": "WA", "bellevue": "WA",
    "austin": "TX", "dallas": "TX", "houston": "TX", "boston": "MA",
    "cambridge": "MA", "dc": "DC",
}


def location_states(location: str) -> set[str]:
    """US state codes mentioned in a location string."""
    states = set()
    for part in re.split(r"[,;/]| - |\s-\s|-", location):
        p = part.strip()
        if not p:
            continue
        if p in US_STATE_CODES:
            states.add(p)
        low = p.lower().rstrip(".")
        if low in _STATE_NAME_TO_CODE:
            states.add(_STATE_NAME_TO_CODE[low])
        if low in _CITY_TO_STATE:
            states.add(_CITY_TO_STATE[low])
        words = p.split()
        if len(words) > 1 and words[-1] in US_STATE_CODES:   # "Santa Clara CA"
            states.add(words[-1])
        if len(words) > 1 and words[0] in US_STATE_CODES:    # "AZ Scottsdale"
            states.add(words[0])
    if re.search(r"\bwashington,?\s*d\.?c\b", location, re.I):
        states.discard("WA")
        states.add("DC")
    return states


def location_in_major_area(location: str) -> bool:
    low = location.lower()
    if config.MAJOR_AREA_ALLOW_REMOTE and (
            re.search(r"\b(remote|nationwide)\b", low)
            or low.strip(" .") in {"united states", "united states of america", "usa", "us"}):
        return True  # bare "United States" is how Jobright lists remote/nationwide roles
    if location_states(location) & config.MAJOR_AREA_STATES:
        return True
    cities = {p.strip().lower().rstrip(".") for p in re.split(r"[,;/]| - ", location)}
    return bool(cities & config.MAJOR_AREA_CITIES)


def in_major_area(job: Job) -> bool:
    return any(location_in_major_area(l) for l in job.locations)


def _norm_company(name: str) -> str:
    s = name.lower().replace("’", "'").replace("'", " ").replace(".", " ")
    s = re.sub(r"[^a-z0-9& ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[4:] if s.startswith("the ") else s


_GOOD = {_norm_company(c) for c in GOOD_COMPANIES}
_HEALTHCARE = {_norm_company(c) for c in HEALTHCARE_COMPANIES}


def _company_in(company: str, names: set[str]) -> bool:
    norm = _norm_company(company)
    return any(norm == g or norm.startswith(g + " ") for g in names)


def is_good_company(company: str) -> bool:
    """Company name starts with a name from good_companies.py (whole words)."""
    return _company_in(company, _GOOD)


# Company names that say they're in healthcare ("MaineHealth", "X Medical
# Center", "Y Therapeutics"). "health(?!y)" so "Healthy Snacks" doesn't count.
_HEALTH_NAME = re.compile(
    r"health(?!y)|medical|hospital|\bclinic\b|pharma|therapeutic|bioscience|"
    r"biotech|biopharma|life sciences|diagnostics|\bmedicine\b|oncology|"
    r"genomics|\bdental\b|surgical", re.I)


def is_healthcare_company(company: str) -> bool:
    """On the HEALTHCARE_COMPANIES list, or a name that says healthcare."""
    return _company_in(company, _HEALTHCARE) or bool(_HEALTH_NAME.search(company))


_LOW_TITLE = re.compile("|".join(config.LOW_QUALITY_TITLE_PATTERNS), re.I)
_LOW_COMPANIES = {_norm_company(c) for c in config.LOW_QUALITY_COMPANIES}


def is_low_quality(job: Job) -> bool:
    """Unpaid/volunteer/commission/work-study titles, or a staffing agency."""
    if _LOW_TITLE.search(job.title):
        return True
    norm = _norm_company(job.company)
    return any(norm == c or norm.startswith(c + " ") for c in _LOW_COMPANIES)


def passes_location_quality(job: Job) -> bool:
    """Tech/business rule: a major-area location, or a well-known company."""
    return in_major_area(job) or is_good_company(job.company)


def is_us(job: Job) -> bool:
    return any(location_is_us(l) for l in job.locations)


_ADVANCED = re.compile(
    r"\b(ph\.?\s?d|m\.?b\.?a|master[’']?s|masters|doctoral|post-?doc)\b|\bms or phd\b|"
    r"\(graduate\)|\bgraduate (student|intern|internship)\b|\badvanced[- ]degree\b|"
    # law school (JD/LLM) roles
    r"\bll\.?m\b|\bj\.?d\.?(?!\s*edwards)(?=\W|$)|\blaw (clerk|student)s?\b|\b[123]L\b|\bpharm\.?d\b",
    re.I,
)
# Stop at the letter boundary before the final period. Don't match the
# "B.A." inside a dotted "M.B.A.".
_BACHELOR = re.compile(r"\b((?<!\.)b\.?[as]|bachelor[’']?s?|undergrad(uate)?)\b", re.I)


def title_is_advanced_degree_only(title: str) -> bool:
    """True if the title asks for an advanced degree and never mentions a
    bachelor's (so "BS or MS" and "BS/MS/PhD" are kept)."""
    return bool(_ADVANCED.search(title)) and not _BACHELOR.search(title)


def is_advanced_degree_only(job: Job) -> bool:
    if job.degrees:  # sources that list degrees (Simplify, DereC4's 🎓)
        return "Bachelor's" not in job.degrees
    return title_is_advanced_degree_only(job.title)


_INTERNSHIP_WORDS = re.compile(
    r"\b(intern\w*|co-?op|apprentic\w*|fellow\w*|externship|trainee|student|"
    r"summer|scholars?|program\w*|analyst program)\b", re.I)
_FULL_TIME = re.compile(r"\bfull[- ]time\b", re.I)


def is_full_time_job(job: Job) -> bool:
    """Feeds occasionally include regular jobs ("... – Full-Time Early
    Career"). Only drop titles that say full-time and nothing internship-like."""
    return bool(_FULL_TIME.search(job.title)) and not _INTERNSHIP_WORDS.search(job.title)


def is_too_old(job: Job, now: float | None = None) -> bool:
    if job.date_posted is None:
        return False
    now = now if now is not None else time.time()
    return now - job.date_posted > config.MAX_AGE_DAYS * 86400


def reject_reason(job: Job, now: float | None = None) -> str | None:
    if not is_us(job):
        return "non-US"
    if is_advanced_degree_only(job):
        return "advanced degree"
    if is_full_time_job(job):
        return "not an internship"
    if is_low_quality(job):
        return "low quality"
    if is_too_old(job, now=now):
        return "too old"
    return None
