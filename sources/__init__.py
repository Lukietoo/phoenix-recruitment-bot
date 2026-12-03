"""Source adapters. Each adapter returns a list of Job objects."""
import re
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
    terms: list[str] = field(default_factory=list)  # e.g. ["Summer 2027"]
    # Set by single-industry sources (e.g. biotech): post to this category
    # unless the job is consulting. Overrides keyword sorting.
    category_override: str | None = None
    # Sub-feed within a source (e.g. "jobright/2026-HR-Internship"), so a
    # newly added repo gets its own quiet first read. None = the source itself.
    feed: str | None = None

    @property
    def feed_name(self) -> str:
        return self.feed or self.source


SOURCE_LABELS = {
    "simplify": "SimplifyJobs",
    "jobright": "intern-list.com (Jobright)",
    "derec": "DereC4 internships-and-newgrad",
    "underclassmen": "Underclassmen Opportunities",
    "biotech": "Biotech Internships (vinaynarahari)",
    "notify": "Notify Business & Finance",
}


_SEASON = re.compile(r"\b(summer|fall|autumn|spring|winter)\b", re.I)
_YEAR = re.compile(r"\b(20[2-3]\d)\b")


def terms_from_title(title: str) -> list[str]:
    """Read the internship term from a title: "Summer Internship 2027" ->
    ["Summer 2027"], "2027 Intern" -> ["2027"], "Summer Intern" -> ["Summer"]."""
    seasons = []
    for m in _SEASON.finditer(title):
        season = "Fall" if m.group(1).lower() == "autumn" else m.group(1).capitalize()
        if season not in seasons:
            seasons.append(season)
    year = _YEAR.search(title)
    if seasons:
        label = "/".join(seasons)
        return [f"{label} {year.group(1)}" if year else label]
    return [year.group(1)] if year else []


def fetch_source(name: str, options: dict, session=None) -> list[Job]:
    """Dispatch to the adapter named `name`."""
    if name == "simplify":
        from sources import simplify
        return simplify.fetch(options["url"], session=session)
    if name == "jobright":
        from sources import jobright
        return jobright.fetch(options["repos"], session=session)
    if name == "biotech":  # same listings.json format as SimplifyJobs
        from sources import simplify
        return simplify.fetch(options["url"], session=session, source="biotech",
                              category_hints={},
                              category_override=options.get("category_override"))
    if name == "notify":
        from sources import notify
        return notify.fetch(options["url"], session=session)
    if name == "derec":
        from sources import derec
        return derec.fetch(options["url"], session=session)
    if name == "underclassmen":
        from sources import underclassmen
        return underclassmen.fetch(options["url"], session=session)
    raise ValueError(f"unknown source: {name}")
