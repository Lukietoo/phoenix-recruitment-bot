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
from sources.markdown import parse_link as _parse_link, split_row as _split_row

log = logging.getLogger(__name__)

README_URL = "https://raw.githubusercontent.com/jobright-ai/{repo}/master/README.md"
CONTINUATION = "↳"
_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_ID_RE = re.compile(r"/jobs/info/([0-9a-zA-Z]+)")


class ParseError(Exception):
    pass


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


def fetch(repos: dict[str, str], session=None, *,
          successful_feeds: set[str] | None = None) -> list[Job]:
    """Fetch every repo. One failing repo is logged and skipped."""
    http = session or requests
    out: list[Job] = []
    by_id: dict[str, Job] = {}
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
        # A successful read counts even when the table is empty or
        # every job was already contributed by another repository.
        if successful_feeds is not None:
            successful_feeds.add(f"jobright/{repo}")
        for job in jobs:
            job.feed = f"jobright/{repo}"
            first = by_id.get(job.id)
            if first is None:
                by_id[job.id] = job
                out.append(job)
            elif first.hint_category == config.DROP and hint != config.DROP:
                # Same job in several repos: a real category (e.g. Management
                # -> business) beats a "drop if unmatched" one (Public Sector).
                first.hint_category = hint
    if ok == 0 and repos:
        raise RuntimeError("all jobright repos failed")
    return out
