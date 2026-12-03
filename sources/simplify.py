"""SimplifyJobs adapter: reads listings.json from the Summer internships repo.

Other repos that publish the same listings.json format (e.g. the biotech
tracker) reuse this adapter with their own source name."""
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


def parse(listings: list[dict], source: str = "simplify",
          category_hints: dict | None = None,
          category_override: str | None = None) -> list[Job]:
    hints = CATEGORY_HINTS if category_hints is None else category_hints
    if isinstance(listings, dict):  # {"updated": ..., "listings": [...]}
        listings = listings.get("listings", [])
    jobs = []
    for item in listings:
        title = (item.get("title") or "").strip()
        terms = [t for t in item.get("terms") or [] if t and t != "N/A"]
        if not item.get("active") or not item.get("is_visible", True):
            continue
        try:
            jobs.append(Job(
                id=str(item["id"]),
                source=source,
                company=(item.get("company_name") or "").strip(),
                title=title,
                locations=[l.strip() for l in item.get("locations") or [] if l and l.strip()],
                url=item.get("url") or "",
                date_posted=int(item["date_posted"]) if item.get("date_posted") else None,
                hint_category=hints.get(item.get("category")),
                degrees=list(item.get("degrees") or []),
                sponsorship=item.get("sponsorship"),
                terms=terms or terms_from_title(title),
                category_override=category_override,
            ))
        except (KeyError, TypeError, ValueError) as e:
            log.warning("%s: skipping malformed listing %r: %s", source, item.get("id"), e)
    return jobs


def fetch(url: str, session=None, **parse_options) -> list[Job]:
    http = session or requests
    resp = http.get(url, timeout=config.HTTP_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return parse(resp.json(), **parse_options)
