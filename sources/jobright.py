"""Jobright adapter: parses the markdown job table in each jobright-ai README.

These repos power intern-list.com. Each README has a table:
| Company | Job Title | Location | Work Model | Date Posted |
Company and title are bold markdown links; the title link is the apply URL.
Rows whose company cell is "↳" belong to the company in the row above.
"""
import calendar
import html
import logging
import re
import time
from datetime import datetime, timezone

import requests

import config
from sources import Job, terms_from_title

log = logging.getLogger(__name__)

README_URL = "https://raw.githubusercontent.com/jobright-ai/{repo}/master/README.md"
CONTINUATION = "↳"
_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_ID_RE = re.compile(r"/jobs/info/([0-9a-zA-Z]+)")


class ParseError(Exception):
    pass


def _split_row(line: str) -> list[str]:
    """Split a markdown table row on unescaped pipes."""
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def _parse_link(cell: str) -> tuple[str, str | None]:
    """'**[Text](url)**' -> (Text, url). Plain text -> (text, None)."""
    s = cell.strip().strip("*").strip()
    if s.startswith("[") and "](" in s and s.endswith(")"):
        split = s.rindex("](")
        return html.unescape(s[1:split]).strip(), s[split + 2:-1].strip()
    return html.unescape(s).strip(), None


def parse_date(text: str, now: float | None = None) -> int | None:
    """'Dec 02' -> unix seconds (UTC midnight). The year is not given, so we
    pick the most recent such date that is not in the future."""
    m = re.match(r"^\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\s*$", text or "")
    if not m or m.group(1).lower() not in _MONTHS:
        return None
    now_dt = datetime.fromtimestamp(now if now is not None else time.time(), tz=timezone.utc)
    month, day = _MONTHS[m.group(1).lower()], int(m.group(2))
    try:
        dt = datetime(now_dt.year, month, day, tzinfo=timezone.utc)
        if (dt - now_dt).days >= 1:  # more than a day in the future -> last year
            dt = datetime(now_dt.year - 1, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None
    return int(dt.timestamp())


def parse_readme(markdown: str, hint_category: str | None = None,
                 now: float | None = None) -> list[Job]:
    """Parse a jobright README into Jobs. Rows for the same company and title
    (one row per location) are merged into one Job with several locations."""
    lines = markdown.splitlines()
    header_idx = next(
        (i for i, l in enumerate(lines)
         if l.strip().startswith("|") and "Company" in l and "Job Title" in l),
        None,
    )
    if header_idx is None:
        raise ParseError("job table header not found")

    jobs: dict[tuple[str, str], Job] = {}
    company = None
    for line in lines[header_idx + 1:]:
        if not line.strip().startswith("|"):
            if jobs:
                break  # end of table
            continue
        cells = _split_row(line)
        if all(set(c) <= set("-: ") for c in cells):
            continue  # separator row
        if len(cells) < 5:
            log.debug("jobright: skipping short row: %s", line)
            continue
        company_cell, title_cell, location, _work_model, date_text = cells[:5]

        if company_cell.strip() == CONTINUATION:
            if company is None:
                continue
        else:
            company, _ = _parse_link(company_cell)
        title, url = _parse_link(title_cell)
        if not title or not url:
            continue
        location = html.unescape(location).strip()

        key = (company.lower(), title.lower())
        if key in jobs:
            if location and location not in jobs[key].locations:
                jobs[key].locations.append(location)
            continue
        m = _ID_RE.search(url)
        jobs[key] = Job(
            id=m.group(1) if m else url,
            source="jobright",
            company=company,
            title=title,
            locations=[location] if location else [],
            url=url,
            date_posted=parse_date(date_text, now=now),
            hint_category=hint_category,
            terms=terms_from_title(title),
        )
    return list(jobs.values())


def fetch(repos: dict[str, str], session=None) -> list[Job]:
    """Fetch every repo. One failing repo is logged and skipped."""
    http = session or requests
    out: list[Job] = []
    seen_ids: set[str] = set()
    ok = 0
    for repo, hint in repos.items():
        url = README_URL.format(repo=repo)
        try:
            resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            jobs = parse_readme(resp.text, hint_category=hint)
        except Exception as e:  # noqa: BLE001 - keep going with other repos
            log.error("jobright: %s failed: %s", repo, e)
            continue
        ok += 1
        for job in jobs:
            if job.id not in seen_ids:  # same job can appear in several repos
                seen_ids.add(job.id)
                out.append(job)
    if ok == 0 and repos:
        raise RuntimeError("all jobright repos failed")
    return out
