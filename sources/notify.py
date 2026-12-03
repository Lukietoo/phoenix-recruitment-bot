"""notify-careers adapter (e.g. summer-2027-business-finance-internships-us).

The README has one table per section (Finance & Accounting, Quant & Trading,
Business, Strategy & Consulting), each with the columns:
| Company | Role | Location | Apply | Date Posted |
Company is bold, "↳" repeats the company above, Location joins several
places with " · ", Apply is a markdown link, Date Posted is "Nov 30".
The list is refreshed about weekly.
"""
import html
import logging
import re
import time

import requests

import config
from sources import Job, terms_from_title
from sources.jobright import parse_date
from sources.markdown import is_separator, parse_link, split_row

log = logging.getLogger(__name__)

CONTINUATION = "↳"


class ParseError(Exception):
    pass


def parse_locations(cell: str) -> list[str]:
    """"A · B", or "<details><summary>21 locations</summary>A<br>B...</details>"."""
    s = re.sub(r"<summary>.*?</summary>", "", cell)
    s = re.sub(r"<br\s*/?>", " · ", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return [l.strip() for l in s.split("·") if l.strip()]


def parse_readme(markdown: str, now: float | None = None) -> list[Job]:
    now = now if now is not None else time.time()
    jobs, company, cols, found = [], None, None, False
    for line in markdown.splitlines():
        if not line.startswith("|"):
            if line.startswith("#"):
                cols = None  # a new section starts a new table
            continue
        cells = split_row(line)
        if is_separator(cells):
            continue
        if cols is None:
            if "Company" in cells and "Role" in cells:
                cols = {name: i for i, name in enumerate(cells)}
                found = True
            continue
        if len(cells) < len(cols):
            continue
        company_cell = cells[cols["Company"]]
        if company_cell.strip() != CONTINUATION:
            company = html.unescape(company_cell.strip().strip("*")).strip()
        title, _ = parse_link(cells[cols["Role"]])
        _, url = parse_link(cells[cols["Apply"]]) if "Apply" in cols else (None, None)
        if not company or not title or not url:
            continue
        date_text = cells[cols["Date Posted"]] if "Date Posted" in cols else ""
        jobs.append(Job(
            id=url,
            source="notify",
            company=company,
            title=title,
            locations=parse_locations(cells[cols["Location"]]) if "Location" in cols else [],
            url=url,
            date_posted=parse_date(date_text, now=now),
            hint_category=config.BUSINESS,
            terms=terms_from_title(title),
        ))
    if not found:
        raise ParseError("job table header not found")
    return jobs


def fetch(url: str, session=None) -> list[Job]:
    http = session or requests
    resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse_readme(resp.text)
