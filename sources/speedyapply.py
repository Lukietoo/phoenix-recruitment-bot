"""SpeedyApply adapter (speedyapply/2027-SWE-College-Jobs, 2027-AI-College-Jobs).

Each README lists US internships in sections (FAANG+, Quant, Other) with:
| Company | Position | Location | [Salary] | Posting | Age |
Company is <a href=...><strong>Name</strong></a>, Posting is an <a href> to
the apply page, Age is "13d". Salary only appears in some sections.
New-grad and international lists live in other files and are not read.
"""
import html
import logging
import re
import time

import requests

import config
from sources import Job, terms_from_title
from sources.derec import parse_age
from sources.markdown import is_separator, split_row

log = logging.getLogger(__name__)

README_URL = "https://raw.githubusercontent.com/speedyapply/{repo}/main/README.md"
_HREF = re.compile(r'href="([^"]+)"')


class ParseError(Exception):
    pass


def _strip_html(cell: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", cell)).strip()


def parse_readme(markdown: str, hint_category: str | None = config.TECH,
                 now: float | None = None) -> list[Job]:
    now = now if now is not None else time.time()
    jobs, cols, section, found = [], None, "", False
    for line in markdown.splitlines():
        if line.startswith("#"):
            section, cols = line.lstrip("#").strip(), None
            continue
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        if is_separator(cells):
            continue
        if cols is None:
            if "Company" in cells and "Position" in cells and "Posting" in cells:
                cols = {name: i for i, name in enumerate(cells)}
                found = True
            continue
        if len(cells) < len(cols):
            continue
        company = _strip_html(cells[cols["Company"]])
        title = _strip_html(cells[cols["Position"]])
        href = _HREF.search(cells[cols["Posting"]])
        if not company or not title or not href:
            continue
        url = html.unescape(href.group(1))
        location = _strip_html(cells[cols["Location"]]) if "Location" in cols else ""
        age = cells[cols["Age"]] if "Age" in cols else ""
        hint = config.BUSINESS if section.lower().startswith("quant") else hint_category
        jobs.append(Job(
            id=url,
            source="speedyapply",
            company=company,
            title=title,
            locations=[l.strip() for l in re.split(r";|<br\s*/?>", location) if l.strip()],
            url=url,
            date_posted=parse_age(age, now),
            hint_category=hint,
            terms=terms_from_title(title),
        ))
    if not found:
        raise ParseError("job table header not found")
    return jobs


def fetch(repos: dict[str, str], session=None, *,
          successful_feeds: set[str] | None = None) -> list[Job]:
    """Fetch every repo; one failing repo is logged and skipped."""
    http = session or requests
    out, seen_ids, ok = [], set(), 0
    for repo, hint in repos.items():
        try:
            resp = http.get(README_URL.format(repo=repo), timeout=config.HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            jobs = parse_readme(resp.text, hint_category=hint)
        except Exception as e:  # noqa: BLE001
            log.error("speedyapply: %s failed: %s", repo, e)
            continue
        ok += 1
        # A successful read counts even when the table is empty or
        # every job was already contributed by another repository.
        if successful_feeds is not None:
            successful_feeds.add(f"speedyapply/{repo}")
        for job in jobs:
            job.feed = f"speedyapply/{repo}"
            if job.id not in seen_ids:
                seen_ids.add(job.id)
                out.append(job)
    if ok == 0 and repos:
        raise RuntimeError("all speedyapply repos failed")
    return out
