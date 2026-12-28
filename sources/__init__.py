"""Source adapters. Each adapter returns a list of Job objects."""
import re
import time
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
    "speedyapply": "SpeedyApply",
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


_EMOJI = re.compile(r"[\U0001F000-\U0001FFFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]")
_MD_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>&])")
_SEASON_END_MONTH = {"Spring": 6, "Summer": 9}


def clean_text(text: str) -> str:
    """Drop emoji and markdown backslash escapes ("\\[Summer 2027\\]")."""
    text = _MD_ESCAPE.sub(r"\1", _EMOJI.sub("", text))
    return re.sub(r"\s+", " ", text).strip()


def is_past_term(term: str, now: float) -> bool:
    """True for terms that are already over, e.g. "Summer 2026" in December
    2026. Feeds sometimes keep last year's term on a new posting."""
    year = _YEAR.search(term)
    if not year:
        return False
    y = int(year.group(1))
    today = time.gmtime(now)
    if y < today.tm_year:
        return True
    if y == today.tm_year:
        season = _SEASON.search(term)
        end = _SEASON_END_MONTH.get(season.group(1).capitalize()) if season else None
        return end is not None and today.tm_mon > end
    return False


def normalize(job: "Job", now: float | None = None) -> "Job":
    """Cleanup applied to every job from every source."""
    now = now if now is not None else time.time()
    job.title = clean_text(job.title)
    job.company = clean_text(job.company)
    terms = [t for t in job.terms if not is_past_term(t, now)]
    if not terms:
        terms = [t for t in terms_from_title(job.title) if not is_past_term(t, now)]
    job.terms = terms
    return job


def fetch_source(name: str, options: dict, session=None, *,
                 successful_feeds: set[str] | None = None) -> list[Job]:
    """Dispatch to the adapter named `name`."""
    if name == "simplify":
        from sources import simplify
        return simplify.fetch(options["url"], session=session)
    if name == "jobright":
        from sources import jobright
        return jobright.fetch(options["repos"], session=session,
                              successful_feeds=successful_feeds)
    if name == "biotech":  # same listings.json format as SimplifyJobs
        from sources import simplify
        return simplify.fetch(options["url"], session=session, source="biotech",
                              category_hints={},
                              category_override=options.get("category_override"))
    if name == "notify":
        from sources import notify
        return notify.fetch(options["url"], session=session)
    if name == "speedyapply":
        from sources import speedyapply
        return speedyapply.fetch(options["repos"], session=session,
                                 successful_feeds=successful_feeds)
    if name == "derec":
        from sources import derec
        return derec.fetch(options["url"], session=session)
    if name == "underclassmen":
        from sources import underclassmen
        return underclassmen.fetch(options["url"], session=session)
    raise ValueError(f"unknown source: {name}")
