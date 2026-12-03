"""Filters: US-only, no advanced-degree-only roles, not too old.

`reject_reason(job)` returns None to keep a job, or a short reason string.
"""
import re
import time

import config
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


def is_us(job: Job) -> bool:
    return any(location_is_us(l) for l in job.locations)


_ADVANCED = re.compile(
    r"\b(ph\.?\s?d|mba|master[’']?s|masters|doctoral|post-?doc)\b|\bms or phd\b|"
    r"\(graduate\)|\bgraduate (student|intern|internship)\b|\badvanced[- ]degree\b|"
    # law school (JD/LLM) roles
    r"\bll\.?m\b|\bj\.?d\.?(?!\s*edwards)(?=\W|$)|\blaw (clerk|student)s?\b|\b[123]L\b|\bpharm\.?d\b",
    re.I,
)
_BACHELOR = re.compile(r"\b(bs|ba|b\.s\.|bachelor[’']?s?|undergrad(uate)?)\b", re.I)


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
    if is_too_old(job, now=now):
        return "too old"
    return None
