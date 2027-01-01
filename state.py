"""seen.json handling and dedup keys."""
import json
import os
import re
import time

import config
from sources import Job

_US_SUFFIX = re.compile(r",?\s*(united states( of america)?|usa|us)\s*$", re.I)
_COMPANY_SUFFIX = re.compile(
    r"\b(inc|llc|llp|ltd|corp|corporation|co|company|plc|lp|group)\b\.?", re.I)


def _norm(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


CITY_ALIASES = {
    "nyc": "new york", "new york city": "new york", "sf": "san francisco",
    "south sf": "south san francisco", "la": "los angeles", "dc": "washington",
    "washington dc": "washington", "washington d c": "washington",
}
MAX_KEYS_PER_JOB = 10


def _city(location: str) -> str:
    loc = _US_SUFFIX.sub("", location)
    city = _norm(loc.split(",")[0])
    return CITY_ALIASES.get(city, city)


def dedup_keys(job: Job) -> list[str]:
    """company|title|city, one key per location (first location first).
    Normalized so the same job from Simplify and Jobright collides even when
    one says "NYC" and the other "New York, NY, United States"."""
    company = _norm(_COMPANY_SUFFIX.sub(" ", job.company))
    title = _norm(job.title)
    cities = list(dict.fromkeys(_city(l) for l in job.locations)) or [""]
    return [f"{company}|{title}|{c}" for c in cities[:MAX_KEYS_PER_JOB]]


def dedup_key(job: Job) -> str:
    """The primary key: company|title|first location."""
    return dedup_keys(job)[0]


def load_seen(path: str = config.SEEN_FILE) -> dict[str, int]:
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        text = f.read().strip()
    return json.loads(text) if text else {}


def prune(seen: dict[str, int], now: float | None = None) -> dict[str, int]:
    now = now if now is not None else time.time()
    cutoff = now - config.SEEN_PRUNE_DAYS * 86400
    return {k: v for k, v in seen.items() if v >= cutoff}


def save_seen(seen: dict[str, int], path: str = config.SEEN_FILE) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(dict(sorted(seen.items())), f, indent=0, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def merge_seen(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    """Union of two seen maps; for a key in both, keep the newer timestamp
    (source markers and refreshed keys must not go backwards)."""
    out = dict(a)
    for k, v in b.items():
        out[k] = max(v, out.get(k, v))
    return out


def merge_file(other_path: str, path: str = config.SEEN_FILE,
               now: float | None = None) -> dict[str, int]:
    """Merge OTHER into seen.json and prune the result. The workflow resets
    to main's (unpruned) seen.json before merging this run's copy, so without
    pruning here old keys would come back every run and seen.json would only
    ever grow."""
    with open(other_path) as f:
        other = json.loads(f.read() or "{}")
    merged = prune(merge_seen(load_seen(path), other), now)
    save_seen(merged, path)
    return merged


if __name__ == "__main__":
    # python state.py merge OTHER.json  -> merges OTHER.json into seen.json
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "merge":
        merge_file(sys.argv[2])
    else:
        sys.exit("usage: python state.py merge OTHER.json")
