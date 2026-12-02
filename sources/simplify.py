"""SimplifyJobs adapter: reads listings.json from the Summer internships repo."""
import logging

import requests

import config
from sources import Job, terms_from_title

log = logging.getLogger(__name__)

# Simplify category -> our category hint
CATEGORY_HINTS = {
    "Software": config.TECH,
    "Software Engineering": config.TECH,
    "AI/ML/Data": config.TECH,
    "Data Science, AI & Machine Learning": config.TECH,
    "Hardware": config.TECH,
    "Product": config.TECH,
    "Product Management": config.TECH,
    "Quant": config.BUSINESS,
}


def parse(listings: list[dict]) -> list[Job]:
    jobs = []
    for item in listings:
        title = (item.get("title") or "").strip()
        terms = [t for t in item.get("terms") or [] if t and t != "N/A"]
        if not item.get("active") or not item.get("is_visible"):
            continue
        try:
            jobs.append(Job(
                id=str(item["id"]),
                source="simplify",
                company=(item.get("company_name") or "").strip(),
                title=title,
                locations=[l.strip() for l in item.get("locations") or [] if l and l.strip()],
                url=item.get("url") or "",
                date_posted=int(item["date_posted"]) if item.get("date_posted") else None,
                hint_category=CATEGORY_HINTS.get(item.get("category")),
                degrees=list(item.get("degrees") or []),
                sponsorship=item.get("sponsorship"),
                terms=terms or terms_from_title(title),
            ))
        except (KeyError, TypeError, ValueError) as e:
            log.warning("simplify: skipping malformed listing %r: %s", item.get("id"), e)
    return jobs


def fetch(url: str, session=None) -> list[Job]:
    http = session or requests
    resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse(resp.json())
