"""A successful sub-feed read must be recorded even without unique jobs."""
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
import requests

import bot
import config

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc).timestamp()


def table(source, title=None, job_id="one"):
    if source == "jobright":
        result = ("| Company | Job Title | Location | Work Model | Date Posted |\n"
                  "| --- | --- | --- | --- | --- |\n")
        if title:
            result += (f"| **[Google](https://example.com)** | "
                       f"**[{title}](https://example.com/jobs/info/{job_id})** | "
                       "Austin, TX | On Site | Dec 28 |\n")
    else:
        result = ("| Company | Position | Location | Posting | Age |\n"
                  "| --- | --- | --- | --- | --- |\n")
        if title:
            result += (f"| Google | {title} | Austin, TX | "
                       f'<a href="https://example.com/jobs/{job_id}">Apply</a> | 0d |\n')
    return result


class Poster:
    def __init__(self):
        self.posts = []

    def post(self, channel, blocks, text):
        self.posts.append((channel, text))
        return True


@pytest.fixture(params=["jobright", "speedyapply"])
def multi_feed(request, monkeypatch):
    source = request.param
    outputs = {
        "feed-a": table(source, "Software Engineer Intern"),
        "feed-b": table(source),
    }

    def get(url, timeout):
        repo = url.split("/")[-3]
        output = outputs[repo]
        if output is None:
            raise requests.ConnectionError("synthetic feed outage")
        return SimpleNamespace(text=output, raise_for_status=lambda: None)

    monkeypatch.setattr(requests, "get", get)
    profile = {
        **config.PROFILES["intern"],
        "sources": [(source, {"repos": {"feed-a": config.TECH,
                                       "feed-b": config.TECH}})],
    }
    return source, profile, outputs


def run(profile, seen, *, first_run):
    poster = Poster()
    stats = bot.run_profile(profile, seen, now=NOW,
                            first_run=first_run, dry_run=False,
                            test_channel=None, poster=poster, max_posts=None)
    return stats, poster


@pytest.mark.parametrize("duplicate", [False, True], ids=["empty", "deduped"])
def test_successful_empty_or_duplicate_feed_is_not_reseeded(multi_feed, duplicate):
    source, profile, outputs = multi_feed
    if duplicate:
        outputs["feed-b"] = outputs["feed-a"]

    seen = {}
    _, poster = run(profile, seen, first_run=True)
    assert not poster.posts

    # The first genuinely new job in an already-read feed must post, not
    # disappear into the quiet initial seed.
    outputs["feed-b"] = table(source, "Data Scientist Intern", "two")
    stats, poster = run(profile, seen, first_run=False)
    assert stats["seeded"] == 0
    assert stats["posted"] == 1
    assert "Data Scientist Intern" in poster.posts[0][1]
    assert bot.source_marker(f"{source}/feed-b") in seen


def test_partial_initial_outage_does_not_seed(multi_feed):
    source, profile, outputs = multi_feed
    outputs["feed-b"] = None
    seen = {}
    with pytest.raises(RuntimeError, match="a source failed on the first run"):
        run(profile, seen, first_run=True)
    assert not seen


def test_partial_outage_after_initialization_does_not_mark_failed_feed(multi_feed):
    source, profile, outputs = multi_feed
    outputs["feed-b"] = None
    seen = {bot.source_marker(f"{source}/feed-a"): int(NOW)}
    stats, poster = run(profile, seen, first_run=False)
    assert stats["failed_sources"] == 1
    assert stats["posted"] == 1
    assert bot.source_marker(f"{source}/feed-b") not in seen

    # A genuinely new or previously unavailable feed is still seeded quietly.
    outputs["feed-b"] = table(source, "Data Scientist Intern", "two")
    stats, poster = run(profile, seen, first_run=False)
    assert stats["seeded"] == 1
    assert not poster.posts
    assert bot.source_marker(f"{source}/feed-b") in seen


def test_every_read_succeeds_with_no_jobs(multi_feed):
    source, profile, outputs = multi_feed
    outputs["feed-a"] = outputs["feed-b"] = table(source)
    seen = {}
    stats, poster = run(profile, seen, first_run=True)
    assert stats["failed_sources"] == 0
    assert not poster.posts
    assert set(seen) == {bot.source_marker(f"{source}/feed-a"),
                         bot.source_marker(f"{source}/feed-b")}


def test_all_feeds_failed_preserves_state(multi_feed):
    source, profile, outputs = multi_feed
    outputs["feed-a"] = outputs["feed-b"] = None
    seen = {bot.source_marker(f"{source}/feed-a"): int(NOW) - 1000}
    original = dict(seen)
    with pytest.raises(RuntimeError, match="every source failed"):
        run(profile, seen, first_run=False)
    assert seen == original
