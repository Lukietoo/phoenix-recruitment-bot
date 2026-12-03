"""Slack message formatting and posting."""
import logging
import time

import config
from sources import SOURCE_LABELS, Job

log = logging.getLogger(__name__)


def _esc(text: str) -> str:
    """Escape text for Slack mrkdwn."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# Simplify's city shorthands, spelled out ("LA" could read as Louisiana).
CITY_SHORTHAND = {
    "NYC": "New York, NY", "SF": "San Francisco, CA", "LA": "Los Angeles, CA",
    "South SF": "South San Francisco, CA",
}


def _link_url(url: str) -> str:
    """Characters that would break Slack's <url|text> link syntax."""
    return url.replace(" ", "%20").replace("|", "%7C").replace("<", "%3C").replace(">", "%3E")


def format_locations(locations: list[str], limit: int = 3) -> str:
    if not locations:
        return "Unknown"
    shown = "; ".join(CITY_SHORTHAND.get(l, l) for l in locations[:limit])
    extra = len(locations) - limit
    return f"{shown} +{extra} more" if extra > 0 else shown


def format_terms(terms: list[str], limit: int = 3) -> str:
    if not terms:
        return "Not listed"
    extra = len(terms) - limit
    shown = ", ".join(terms[:limit])
    return f"{shown} +{extra} more" if extra > 0 else shown


def format_posted(date_posted: int | None, now: float | None = None) -> str:
    if date_posted is None:
        return "Unknown"
    now = now if now is not None else time.time()
    days = max(0, int((now - date_posted) // 86400))
    return "Posted today" if days == 0 else f"Posted {days}d ago"


def build_message(job: Job, category: str, job_label: str = "Internship",
                  now: float | None = None) -> tuple[list[dict], str]:
    """Return (blocks, fallback_text) for one job."""
    headline = f"[{job_label}] {job.title} — {job.company}"
    source = SOURCE_LABELS.get(job.source, job.source)
    cat_label = config.CATEGORY_LABELS.get(category, category)
    blocks = [
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*<{_link_url(job.url)}|{_esc(headline)}>*"},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Company*\n{_esc(job.company)}"},
                {"type": "mrkdwn",
                 "text": f"*Location*\n{_esc(format_locations(job.locations))}"},
                {"type": "mrkdwn",
                 "text": f"*Date Posted*\n{format_posted(job.date_posted, now)}"},
                {"type": "mrkdwn", "text": f"*Term*\n{_esc(format_terms(job.terms))}"},
            ],
        },
        {
            "type": "actions",
            "elements": [{
                "type": "button",
                "text": {"type": "plain_text", "text": "Apply"},
                "url": job.url,
                "action_id": "apply",
            }],
        },
        {
            "type": "context",
            "elements": [{"type": "mrkdwn",
                          "text": f"Source: {_esc(source)} • {_esc(cat_label)}"}],
        },
    ]
    return blocks, f"{headline} — {job.url}"


class SlackPoster:
    """Posts messages with a delay between posts and one retry on 429."""

    def __init__(self, client, delay: float = config.POST_DELAY_SECONDS,
                 sleep=time.sleep):
        self.client = client
        self.delay = delay
        self.sleep = sleep
        self._posted_once = False

    def post(self, channel: str, blocks: list[dict], text: str) -> bool:
        from slack_sdk.errors import SlackApiError

        if self._posted_once:
            self.sleep(self.delay)
        self._posted_once = True
        for attempt in (1, 2):
            try:
                self.client.chat_postMessage(
                    channel=channel, blocks=blocks, text=text,
                    unfurl_links=False, unfurl_media=False,
                )
                return True
            except SlackApiError as e:
                status = getattr(e.response, "status_code", None)
                if status == 429 and attempt == 1:
                    retry_after = int(e.response.headers.get("Retry-After", 30))
                    log.warning("rate limited; waiting %ss", retry_after)
                    self.sleep(retry_after)
                    continue
                log.error("post to #%s failed: %s", channel,
                          e.response.get("error") if e.response else e)
                return False
            except Exception as e:  # noqa: BLE001 - network errors etc.
                log.error("post to #%s failed: %s", channel, e)
                return False
        return False
