"""Google Sheet log of every job the bot posts.

The bot sends new rows to a small Google Apps Script web app attached to the
club's sheet (apps_script/Code.gs). The script checks a shared token, skips
rows it already has (so a retry never duplicates), and inserts new jobs at
the top of "All Jobs". Members get comment access only; nobody but the bot
edits the rows.

Env vars (GitHub secrets): SHEETS_WEBHOOK_URL, SHEETS_WEBHOOK_TOKEN.
If they aren't set, the sheet is skipped. Rows that can't be sent are kept in
sheet_queue.json and sent on the next run.
"""
import json
import logging
import os
import re
import time

import requests

import config
from classify import consulting_firm_name
from filters import is_good_company, is_healthcare_company
from sources import SOURCE_LABELS, Job

log = logging.getLogger(__name__)

QUEUE_FILE = "sheet_queue.json"
_UNDERCLASS = re.compile(r"\b(freshman|freshmen|sophomores?|first[- ]year|second[- ]year)\b", re.I)


def _iso(ts: float | None) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts else ""


def tags(job: Job) -> list[str]:
    out = []
    if consulting_firm_name(job.company):
        out.append("Consulting firm")
    if is_healthcare_company(job.company) or job.category_override:
        out.append("Healthcare company")
    if is_good_company(job.company):
        out.append("Well-known company")
    if job.source == "underclassmen" or _UNDERCLASS.search(job.title):
        out.append("Underclassmen")
    return out


def build_row(job: Job, category: str, key: str, now: float,
              slack_link: str | None) -> dict:
    """One sheet row. Dates are YYYY-MM-DD; the sheet shows them as 12/03/26."""
    return {
        "key": key,
        "date_added": _iso(now),
        "date_posted": _iso(job.date_posted),
        "company": job.company,
        "role": job.title,
        "channel": config.CATEGORY_LABELS.get(category, category),
        "location": "; ".join(job.locations),
        "term": ", ".join(job.terms),
        "apply_url": job.url,
        "source": SOURCE_LABELS.get(job.source, job.source),
        "tags": ", ".join(tags(job)),
        "slack_url": slack_link or "",
        "consulting_firm": consulting_firm_name(job.company) or "",
    }


def load_queue(path: str = QUEUE_FILE) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        text = f.read().strip()
    return json.loads(text) if text else []


def save_queue(rows: list[dict], path: str = QUEUE_FILE) -> None:
    if rows:
        with open(path, "w") as f:
            json.dump(rows, f, indent=1, ensure_ascii=False)
            f.write("\n")
    elif os.path.exists(path):
        os.remove(path)


def send_rows(rows: list[dict], url: str, token: str, session=None,
              sleep=time.sleep, attempts: int = 3) -> bool:
    """POST rows to the Apps Script web app. True if the sheet accepted them."""
    if not rows:
        return True
    http = session or requests
    body = {"token": token, "rows": rows}
    for attempt in range(1, attempts + 1):
        try:
            resp = http.post(url, json=body, timeout=60)
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("ok"):
                log.info("sheet: added %s of %d rows", data.get("added"), len(rows))
                return True
            log.warning("sheet: attempt %d failed: HTTP %s %s", attempt,
                        resp.status_code, str(data)[:200])
        except Exception as e:  # noqa: BLE001
            log.warning("sheet: attempt %d failed: %s", attempt, e)
        if attempt < attempts:
            sleep(5 * attempt)
    return False


def flush(new_rows: list[dict], url: str | None, token: str | None,
          queue_path: str = QUEUE_FILE, session=None, sleep=time.sleep) -> bool:
    """Send queued + new rows; keep them queued if the sheet is unreachable."""
    if not url or not token:
        return True  # sheet not set up; nothing to do
    rows = load_queue(queue_path) + new_rows
    ok = send_rows(rows, url, token, session=session, sleep=sleep)
    save_queue([] if ok else rows, queue_path)
    if not ok:
        print(f"::warning::couldn't reach the Google Sheet; {len(rows)} rows queued for next run")
    return ok
