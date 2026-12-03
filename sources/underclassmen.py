"""cjxsez/underclassmen-opportunities adapter.

A curated list for freshmen and sophomores, every major. The README has one
table per section, and the sections use different column names, so columns
are found by header name. Roles are long ("Ignite — Software Engineering,
Summer 2027 (First-/Second-Year; ...) — Deadline: October 18, 2026"), so the
title is cut at the first " (" and the deadline is dropped.
"""
import html
import logging
import re
import time
from datetime import datetime, timezone

import requests

import config
from sources import Job, terms_from_title
from sources.markdown import split_row, table_rows

log = logging.getLogger(__name__)

# Section heading (prefix match) -> category hint. Sections not listed here
# (scholarships, state grants, ambassador programs, resources) are skipped.
SECTIONS = {
    "Underclassmen Internships": None,          # classify by keywords
    "Underclassmen Programs": config.PROGRAMS,
    "Underclassmen Research Programs": config.PROGRAMS,
    "HBCU Opportunities": config.PROGRAMS,
    "Women & Gender-Minority Opportunities": config.PROGRAMS,
}

COMPANY_COLS = ("Organization", "University/Organization", "Company")
TITLE_COLS = ("Role", "Program", "Opportunity")
OPEN_STATUSES = ("OPEN", "CLOSING SOON")
_HREF = re.compile(r'href="([^"]+)"')
_DATE = re.compile(r"^([A-Z][a-z]+)\.?\s+(\d{1,2}),\s*(\d{4})")


class ParseError(Exception):
    pass


def parse_date(text: str) -> int | None:
    m = _DATE.match(text.strip())
    if not m:
        return None
    for fmt in ("%b %d %Y", "%B %d %Y"):
        try:
            dt = datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", fmt)
            return int(dt.replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            continue
    return None


def clean_title(text: str) -> str:
    t = html.unescape(re.sub(r"\*+", "", text)).strip()
    t = re.split(r"\s+—\s+Deadline:", t)[0]
    t = re.split(r"\s+\(", t)[0]
    return t.strip(" —-")


def parse_locations(text: str) -> list[str]:
    s = re.sub(r"\s*\([^)]*\)", "", html.unescape(text))
    s = re.split(r"\s+—\s+", s)[0].strip()  # "Alpharetta, GA — Atlanta office"
    if not s:
        return []
    return [p.strip() for p in re.split(r";|\s+/\s+(?=[^,]*,\s*[A-Z]{2}\b)", s) if p.strip()]


def _col(header: list[str], names: tuple[str, ...]) -> int | None:
    for i, h in enumerate(header):
        if h in names:
            return i
    return None


def parse_readme(markdown: str, now: float | None = None) -> list[Job]:
    lines = markdown.splitlines()
    jobs, found_table = [], False
    hint, in_section = None, False
    for i, line in enumerate(lines):
        if line.startswith("## "):
            name = line[3:].strip()
            match = next((k for k in SECTIONS if name.startswith(k)), None)
            in_section, hint = match is not None, SECTIONS.get(match)
            continue
        if not (in_section and line.startswith("|") and "Status" in line):
            continue
        header = [c.strip() for c in split_row(line)]
        ci, ti = _col(header, COMPANY_COLS), _col(header, TITLE_COLS)
        li, ai = _col(header, ("Location",)), _col(header, ("Application",))
        di = _col(header, ("Date Posted",))
        if None in (ci, ti, ai):
            continue
        found_table = True
        for cells in table_rows(lines, i):
            if len(cells) < len(header):
                continue
            status = re.sub(r"[*\[\]]", "", cells[0]).upper()
            if not any(s in status for s in OPEN_STATUSES):
                continue
            href = _HREF.search(cells[ai]) or re.search(r"\]\(([^)]+)\)", cells[ai])
            if not href:
                continue
            url = html.unescape(href.group(1))
            title = clean_title(cells[ti])
            jobs.append(Job(
                id=url,
                source="underclassmen",
                company=html.unescape(re.sub(r"\*+", "", cells[ci])).strip(),
                title=title,
                locations=parse_locations(cells[li]) if li is not None else [],
                url=url,
                date_posted=parse_date(cells[di]) if di is not None else None,
                hint_category=hint,
                terms=terms_from_title(cells[ti].split(" — Deadline:")[0]),
            ))
    if not found_table:
        raise ParseError("no opportunity tables found")
    return jobs


def fetch(url: str, session=None) -> list[Job]:
    http = session or requests
    resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse_readme(resp.text)
