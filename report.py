"""Volume report on live data (ignores seen.json, posts nothing).

    python report.py            # 10 samples per channel + daily volume
    python report.py --days 2   # averaging window in calendar days. Busy
                                # Jobright repos cap at 100 rows (~2 days), so
                                # a 7-day window undercounts them.
"""
import argparse
import logging
import re
import time
from collections import Counter, defaultdict

import config
from bot import evaluate, fetch_all
from classify import target_categories
from slack_post import format_locations, format_posted


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--profile", default="intern")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)

    now = time.time()
    profile = config.PROFILES[args.profile]
    jobs, failed, _ = fetch_all(profile)
    cands = evaluate(jobs, now)
    passing = [c for c in cands if c.category]
    # whole UTC calendar days, including today (Jobright dates are day-only)
    window_start = (now // 86400 - (args.days - 1)) * 86400

    by_cat = defaultdict(list)
    for c in passing:
        for cat in target_categories(c.job, c.category):
            by_cat[cat].append(c)

    print(f"Sources failed: {failed}. Listings fetched: {len(jobs)}; "
          f"unique: {len(cands)}; pass filters: {len(passing)}")
    print("Filtered out:", dict(Counter(c.reject_reason for c in cands if c.reject_reason)))

    print(f"\nDAILY VOLUME (passing jobs posted in the last {args.days} calendar days / {args.days})")
    print(f"{'channel':42} {'per day':>8} {'simplify':>9} {'jobright':>9}")
    for cat in config.CATEGORIES:
        recent = [c for c in by_cat[cat]
                  if c.job.date_posted and c.job.date_posted >= window_start]
        src = Counter(c.job.source for c in recent)
        print(f"#{profile['channels'][cat]:41} {len(recent) / args.days:8.1f} "
              f"{src['simplify'] / args.days:9.1f} {src['jobright'] / args.days:9.1f}")

    for cat in config.CATEGORIES:
        items = sorted(by_cat[cat], key=lambda c: -(c.job.date_posted or 0))
        print(f"\n#{profile['channels'][cat]} — {args.samples} most recent of {len(items)}")
        for c in items[:args.samples]:
            j = c.job
            print(f"  - {j.title} — {j.company} | {format_locations(j.locations)} | "
                  f"{format_posted(j.date_posted, now)} | {j.source}")

    consult_word = re.compile(r"\bconsult\w*", re.I)
    elsewhere = [c for c in passing
                 if consult_word.search(c.job.title) and c.category != config.CONSULTING]
    print(f"\nTitles with 'consult' that landed outside #consulting: {len(elsewhere)}")
    for c in elsewhere[:15]:
        print(f"  - [{c.category}] {c.job.title} — {c.job.company}")


if __name__ == "__main__":
    main()
