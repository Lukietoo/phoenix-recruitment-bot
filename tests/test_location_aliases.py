"""A previously posted, multi-location listing should survive location updates."""
import time
from types import SimpleNamespace

import requests
import slack_sdk

import bot
import config
import state
from sources import Job


def test_location_updates_do_not_repost_through_cli(tmp_path, monkeypatch):
    now = int(time.time())
    listing = {
        "id": "fictional-stable-job", "active": True, "is_visible": True,
        "company_name": "Google", "title": "Software Engineer Intern 2027",
        "locations": ["New York, NY"], "url": "https://fixture.invalid/apply/same-job",
        "date_posted": now, "terms": ["Summer 2027"], "category": "Software",
    }
    posts, rows = [], []

    def get(url, **kwargs):
        assert url == "https://fixture.invalid/feed"
        return SimpleNamespace(json=lambda: [listing], raise_for_status=lambda: None)

    def post(url, json, timeout):
        assert url == "https://fixture.invalid/sheet"
        assert json["token"] == "fixture"
        rows.extend(json["rows"])
        return SimpleNamespace(content=b"x", status_code=200,
                               json=lambda: {"ok": True, "added": len(json["rows"])})

    class FakeSlack:
        def __init__(self, token):
            assert token == "fixture"

        def chat_postMessage(self, **kwargs):
            posts.append(kwargs)
            return {"channel": kwargs["channel"], "ts": "123.456"}

        def chat_getPermalink(self, **kwargs):
            return {"permalink": "https://fixture.invalid/post"}

    def no_network(*args, **kwargs):
        raise AssertionError("unexpected live socket")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(slack_sdk, "WebClient", FakeSlack)
    monkeypatch.setattr("socket.socket.connect", no_network)
    monkeypatch.setattr(config, "ACTIVE_PROFILES", ["intern"])
    monkeypatch.setitem(config.PROFILES, "intern", {
        **config.PROFILES["intern"],
        "sources": [("simplify", {"url": "https://fixture.invalid/feed"})],
    })
    for key, value in {
        "DRY_RUN": "0", "TEST_CHANNEL": "", "MAX_POSTS": "",
        "SLACK_BOT_TOKEN": "fixture",
        "SHEETS_WEBHOOK_URL": "https://fixture.invalid/sheet",
        "SHEETS_WEBHOOK_TOKEN": "fixture",
    }.items():
        monkeypatch.setenv(key, value)
    state.save_seen({bot.source_marker("simplify"): now})

    assert bot.main() == 0
    assert len(posts) == len(rows) == 1
    listing["locations"] = ["New York, NY", "Boston, MA"]
    assert bot.main() == 0
    assert len(posts) == len(rows) == 1
    assert "google|software engineer intern 2027|boston" in state.load_seen()

    listing["locations"] = ["Boston, MA"]
    assert bot.main() == 0
    assert len(posts) == len(rows) == 1


def test_refresh_does_not_seed_entirely_unseen_multilocation_job():
    job = Job(id="new", source="simplify", company="Google", title="New Intern",
              locations=["New York, NY", "Boston, MA"], url="https://fixture.invalid", date_posted=None)
    c = bot.Candidate(job, state.dedup_keys(job))
    seen = {}
    assert bot.refresh_seen(seen, [c], time.time()) == 0
    assert seen == {}
