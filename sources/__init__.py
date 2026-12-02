"""Source adapters. Each adapter returns a list of Job objects."""
from dataclasses import dataclass, field


@dataclass
class Job:
    id: str
    source: str                      # "simplify" or "jobright"
    company: str
    title: str
    locations: list[str]
    url: str
    date_posted: int | None          # unix seconds, or None if unknown
    hint_category: str | None = None  # category guess from the source
    degrees: list[str] = field(default_factory=list)
    sponsorship: str | None = None


SOURCE_LABELS = {
    "simplify": "SimplifyJobs",
    "jobright": "intern-list.com (Jobright)",
}


def fetch_source(name: str, options: dict, session=None) -> list[Job]:
    """Dispatch to the adapter named `name`."""
    if name == "simplify":
        from sources import simplify
        return simplify.fetch(options["url"], session=session)
    if name == "jobright":
        from sources import jobright
        return jobright.fetch(options["repos"], session=session)
    raise ValueError(f"unknown source: {name}")
