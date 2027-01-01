"""Phoenix Opportunities Bot: post new internship listings to Slack.

Env vars:
  SLACK_BOT_TOKEN  xoxb- token (required unless DRY_RUN=1)
  DRY_RUN=1        print what would post; don't post or touch seen.json
  TEST_CHANNEL     send every post to this channel instead of the real ones.
                   Skips first-run seeding and never writes seen.json.
  MAX_POSTS        cap on total posts this run (default: 5 with TEST_CHANNEL)
  SHEETS_WEBHOOK_URL, SHEETS_WEBHOOK_TOKEN
                   Google Sheet web app (apps_script/Code.gs); optional
"""
import logging
import os
import sys
import time
from collections import defaultdict
from dataclasses import dataclass

import config
import filters
import sheets
import state
from classify import classify, is_consulting_firm, is_sponsor, target_categories
from slack_post import (SlackPoster, build_message, format_locations,
                        format_posted, format_terms)
from sources import Job, fetch_source, normalize

log = logging.getLogger("bot")


@dataclass
class Candidate:
    job: Job
    keys: list[str]                   # dedup keys, one per location
    category: str | None = None       # set if the job passed the filters
    reject_reason: str | None = None  # set if a filter dropped it


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader for local runs (Actions uses repo secrets)."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def fetch_all(profile: dict) -> tuple[list[Job], int, set[str]]:
    """Fetch every source in the profile. Returns (jobs, failed_feed_count,
    names of the feeds that worked). A feed is a source, or one repo inside a
    multi-repo source like Jobright. Track successful reads independently of
    returned jobs, because a feed may be empty or entirely deduplicated."""
    jobs, failed, ok = [], 0, set()
    for name, options in profile["sources"]:
        multi_feed = name in ("jobright", "speedyapply")
        expected = ({f"{name}/{repo}" for repo in options.get("repos", {})}
                    if multi_feed else {name})
        read_feeds: set[str] = set()
        try:
            got = [normalize(j) for j in fetch_source(
                name, options, successful_feeds=read_feeds)]
            if not multi_feed:
                read_feeds.add(name)
            log.info("%s: %d listings", name, len(got))
            jobs.extend(got)
            ok.update(read_feeds)
            failed += len(expected - read_feeds)
        except Exception as e:  # noqa: BLE001 - one source failing is OK
            log.error("source %s failed: %s", name, e)
            failed += len(expected) or 1
    return jobs, failed, ok


def evaluate(jobs: list[Job], now: float) -> list[Candidate]:
    """Dedup within the run, then filter and classify. Earlier sources win
    (Simplify is listed first, so its copy is kept)."""
    out, taken, variants = [], set(), state.VariantIndex()
    for job in jobs:
        keys = state.dedup_keys(job)
        if any(k in taken for k in keys) or variants.matches(keys):
            continue
        taken.update(keys)
        for k in keys:
            variants.add(k)
        reason = filters.reject_reason(job, now=now)
        category = None if reason else classify(job)
        if category is None and reason is None:
            reason = "no matching channel"
        if category in config.MAJOR_AREA_CATEGORIES and not filters.passes_location_quality(job):
            category, reason = None, "outside major areas"
        out.append(Candidate(job, keys, category, reason))
    return out


def mark_seen(seen: dict[str, int], c: Candidate, now: float) -> None:
    for k in c.keys:
        seen.setdefault(k, int(now))


def refresh_seen(seen: dict[str, int], cands: list["Candidate"], now: float) -> int:
    """Jobs still listed keep their seen keys alive. Without this, a job with
    no posted date that stays listed 90+ days would be pruned and posted
    again. Record newly observed location keys for an already-seen listing,
    so a later feed update removing the original location cannot post it
    twice. Old keys refresh only after SEEN_REFRESH_DAYS."""
    cutoff = now - config.SEEN_REFRESH_DAYS * 86400
    n = 0
    for c in cands:
        if not any(k in seen for k in c.keys):
            continue  # no existing identity; keep failed/overflow/new jobs retryable
        for k in c.keys:
            if k not in seen or seen[k] < cutoff:
                seen[k] = int(now)
                n += 1
    return n


def source_marker(name: str) -> str:
    """seen.json entry recording that a source has been read before."""
    return f"__source__|{name}"


def goes_to_slack(c: "Candidate") -> bool:
    """Tech/business jobs only reach Slack at well-known companies; every
    other channel posts everything. The rest still go to the sheet."""
    if c.category not in config.SLACK_GOOD_COMPANIES_ONLY:
        return True
    company = c.job.company
    return (filters.is_good_company(company) or is_consulting_firm(company)
            or is_sponsor(company))


def _sort_key(c: Candidate):
    # oldest first; unknown dates last
    return (c.job.date_posted is None, c.job.date_posted or 0)


def run_profile(profile: dict, seen: dict[str, int], *, now: float,
                first_run: bool, dry_run: bool, test_channel: str | None,
                poster: SlackPoster | None, max_posts: int | None) -> dict:
    jobs, failed_sources, ok_sources = fetch_all(profile)
    if not ok_sources:
        raise RuntimeError("every source failed")
    if first_run and failed_sources and not dry_run and not test_channel:
        # Seeding without a source would make it flood the channels later.
        raise RuntimeError("a source failed on the first run; not seeding")

    evaluated = evaluate(jobs, now)
    writes_state = not dry_run and not test_channel
    # Seen before under a short/long company name ("Anduril" vs "Anduril
    # Industries"): not new. Record its own keys so it stays known.
    index = state.VariantIndex(seen)
    variants = {id(c) for c in evaluated
                if not any(k in seen for k in c.keys) and index.matches(c.keys)}
    if writes_state:
        refresh_seen(seen, evaluated, now)
        for c in evaluated:
            if id(c) in variants:
                mark_seen(seen, c, now)
    if variants:
        log.info("%d jobs already seen under another company name", len(variants))
    cands = [c for c in evaluated
             if id(c) not in variants and not any(k in seen for k in c.keys)]
    rejected = [c for c in cands if c.reject_reason]
    new = sorted((c for c in cands if c.category), key=_sort_key)
    log.info("%d new jobs pass filters, %d new jobs filtered out",
             len(new), len(rejected))

    stats = {"posted": 0, "failed": 0, "overflow": 0, "seeded": 0,
             "failed_sources": failed_sources, "sheet_rows": [], "sheet_only": 0}
    if writes_state:
        for c in rejected:  # never re-check filtered-out jobs
            mark_seen(seen, c, now)

    # A source read for the first time (added to config after the bot went
    # live): record its current jobs quietly instead of posting its backlog.
    new_sources = {s for s in ok_sources if source_marker(s) not in seen}
    if not first_run and new_sources:
        quiet = [c for c in new if c.job.feed_name in new_sources]
        new = [c for c in new if c.job.feed_name not in new_sources]
        if writes_state:
            for c in quiet:
                mark_seen(seen, c, now)
            stats["seeded"] += len(quiet)
        log.info("new feed(s) %s: recorded %d jobs without posting",
                 sorted(new_sources), len(quiet))
    if writes_state:
        for s in ok_sources:  # refreshed every run so they're never pruned
            seen[source_marker(s)] = int(now)

    if first_run and not test_channel:
        if dry_run:
            print(f"\nFIRST RUN: a real run would record {len(new)} passing "
                  f"jobs as seen and post nothing. Showing what a normal run "
                  f"would post instead.\n")
        else:
            for c in new:
                mark_seen(seen, c, now)
            stats["seeded"] = len(new)
            log.info("first run: seeded %d jobs, posted nothing", len(new))
            return stats

    channels = profile["channels"]
    per_channel = defaultdict(int)
    plan: dict[str, list[Candidate]] = defaultdict(list)
    total = 0
    sheet_only = []
    for c in new:
        if not goes_to_slack(c):
            # Smaller company in tech/business: sheet only, no Slack post and
            # no per-channel cap. Recorded now; the sheet queue retries it.
            stats["sheet_only"] += 1
            sheet_only.append(c)
            if writes_state:
                mark_seen(seen, c, now)
                stats["sheet_rows"].append(
                    sheets.build_row(c.job, c.category, c.keys[0], now, None))
            continue
        targets = [channels[cat] for cat in target_categories(c.job, c.category)]
        if any(per_channel[ch] >= config.MAX_POSTS_PER_CHANNEL for ch in targets) \
                or (max_posts is not None and total >= max_posts):
            stats["overflow"] += 1  # stays unseen; posts next run
            continue
        for ch in targets:
            per_channel[ch] += 1
        total += 1

        if dry_run:
            for ch in targets:
                plan[ch].append(c)
            continue

        results, slack_link = [], None
        for cat in target_categories(c.job, c.category):
            blocks, text = build_message(c.job, cat, profile["label"], now=now)
            results.append(poster.post(test_channel or channels[cat], blocks, text))
            if len(results) == 1:
                slack_link = getattr(poster, "last_permalink", None)
            if not results[0]:
                break  # main post failed; leave unseen and retry next run
        if results[0]:
            # Main post is up. Mark seen even if a sponsor cross-post failed,
            # otherwise the main channel would get a duplicate next run.
            stats["posted"] += 1
            if not test_channel:
                mark_seen(seen, c, now)
                stats["sheet_rows"].append(
                    sheets.build_row(c.job, c.category, c.keys[0], now, slack_link))
        if not all(results):
            stats["failed"] += 1

    if dry_run:
        print_plan(profile, plan, stats, now)
        by_ch = defaultdict(int)
        for c in sheet_only:
            by_ch[channels[c.category]] += 1
        print(f"Sheet only (smaller companies, not posted to Slack): "
              f"{len(sheet_only)} {dict(by_ch)}")
    return stats


def print_plan(profile: dict, plan: dict, stats: dict, now: float) -> None:
    print("=" * 70)
    print(f"DRY RUN — would post (cap {config.MAX_POSTS_PER_CHANNEL}/channel):")
    for cat in config.CATEGORIES:
        ch = profile["channels"][cat]
        items = plan.get(ch, [])
        print(f"\n#{ch}: {len(items)}")
        for c in items:
            j = c.job
            print(f"  - {j.title} — {j.company} | {format_locations(j.locations)}"
                  f" | {format_posted(j.date_posted, now)} | {format_terms(j.terms)}"
                  f" | {j.source}")
    print(f"\nOverflow (would post next run): {stats['overflow']}")
    print("=" * 70)


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_dotenv()
    dry_run = os.environ.get("DRY_RUN", "") not in ("", "0", "false")
    test_channel = os.environ.get("TEST_CHANNEL", "").strip().lstrip("#") or None
    max_posts = os.environ.get("MAX_POSTS")
    max_posts = int(max_posts) if max_posts else (5 if test_channel else None)
    now = time.time()

    raw_seen = state.load_seen()
    first_run = not raw_seen
    seen = state.prune(raw_seen, now)

    poster = None
    if not dry_run:
        token = os.environ.get("SLACK_BOT_TOKEN")
        if not token:
            log.error("SLACK_BOT_TOKEN is not set")
            return 2
        from slack_sdk import WebClient
        poster = SlackPoster(WebClient(token=token))
    if test_channel:
        log.info("TEST_CHANNEL=%s: all posts go there; seen.json untouched; "
                 "max %s posts", test_channel, max_posts)

    exit_code = 0
    sheet_rows: list[dict] = []
    try:
        for name in config.ACTIVE_PROFILES:
            try:
                stats = run_profile(
                    config.PROFILES[name], seen, now=now, first_run=first_run,
                    dry_run=dry_run, test_channel=test_channel, poster=poster,
                    max_posts=max_posts)
            except RuntimeError as e:
                log.error("profile %s: %s", name, e)
                exit_code = 1
                continue
            sheet_rows.extend(stats.pop("sheet_rows"))
            log.info("profile %s: %s", name, stats)
            if stats["failed_sources"]:
                print("::warning::a source failed this run; see log")
            if stats["failed"]:
                exit_code = 1
    finally:
        if not dry_run and not test_channel:
            state.save_seen(seen)
            log.info("saved %d seen keys", len(seen))
            # Log the posted jobs to the Google Sheet (if it's set up). A
            # failure never fails the run; rows wait in sheet_queue.json.
            sheets.flush(sheet_rows, os.environ.get("SHEETS_WEBHOOK_URL"),
                         os.environ.get("SHEETS_WEBHOOK_TOKEN"))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
