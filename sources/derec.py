"""DereC4/internships-and-newgrad adapter.

The README has one big table: | Company | Role | Location | Age |
The role is a markdown link to the apply page. Age is "0d", "12d", "1mo",
"N/A" or "Date unknown". Emoji markers in the role: 🎓 = advanced degree
required, 🛂 = no sponsorship, 🇺🇸 = US citizenship required.
This list is mostly tech (SWE, quant, AI/ML, data) and partly copied from
SimplifyJobs, so many rows dedup against the Simplify source.
"""
import logging
import re
import time

import requests

import config
from sources import Job, terms_from_title
from sources.markdown import is_separator, parse_link, split_row

log = logging.getLogger(__name__)

ADVANCED_DEGREE = "🎓"
_EMOJI = re.compile(r"[\U0001F000-\U0001FFFF☀-➿️]")
_AGE = re.compile(r"^(\d+)\s*(d|mo)$")
_N_LOCATIONS = re.compile(r"^\d+\s+locations?", re.I)
# split "Framingham, MA, Atlanta, GA" after each ", XX" state code
_LOC_SPLIT = re.compile(r"(?<=,\s[A-Z]{2})(?:,\s*|\s+)(?!\s*(?:United States|USA|US)\b)")


class ParseError(Exception):
    pass


def parse_age(text: str, now: float) -> int | None:
    m = _AGE.match(text.strip())
    if not m:
        return None
    days = int(m.group(1)) * (30 if m.group(2) == "mo" else 1)
    return int(now - days * 86400)


def parse_locations(text: str) -> list[str]:
    s = _N_LOCATIONS.sub("", text.strip())
    s = re.sub(r"\s*\+\d+$", "", s).rstrip(".").rstrip(",").strip()
    if not s:
        return []
    return [p.strip() for p in _LOC_SPLIT.split(s) if p and p.strip()]


def parse_readme(markdown: str, now: float | None = None) -> list[Job]:
    now = now if now is not None else time.time()
    lines = markdown.splitlines()
    header = next((i for i, l in enumerate(lines)
                   if l.startswith("|") and "Company" in l and "Role" in l and "Age" in l),
                  None)
    if header is None:
        raise ParseError("job table header not found")

    # The table is split into chunks by HTML-comment dividers ("0d divider"),
    # so read every table row after the header until the next heading.
    rows = []
    for line in lines[header + 1:]:
        if line.startswith("#"):
            break
        if line.startswith("|"):
            cells = split_row(line)
            if not is_separator(cells):
                rows.append(cells)

    jobs, company = [], None
    for cells in rows:
        if len(cells) < 4:
            continue
        company_cell, role_cell, location, age = cells[:4]
        if company_cell.strip() != "↳":
            company, _ = parse_link(company_cell)
        if not company:
            continue
        raw_title, url = parse_link(role_cell)
        if not url:
            continue
        title = re.sub(r"\s+", " ", _EMOJI.sub("", raw_title)).strip()
        jobs.append(Job(
            id=url,
            source="derec",
            company=company,
            title=title,
            locations=parse_locations(location),
            url=url,
            date_posted=parse_age(age, now),
            hint_category=config.TECH,
            degrees=["Master's/PhD"] if ADVANCED_DEGREE in raw_title else [],
            terms=terms_from_title(title),
        ))
    return jobs


def fetch(url: str, session=None) -> list[Job]:
    http = session or requests
    resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse_readme(resp.text)
