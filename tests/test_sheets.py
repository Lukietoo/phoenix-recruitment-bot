"""Google Sheet logging: rows, retries, the queue, and bot wiring."""
import json
import time
from types import SimpleNamespace

import bot
import config
import sheets
import state
from slack_post import SlackPoster
from sources import Job

NOW = time.time()


def job(title="Strategy Analyst Intern", company="Deloitte", source="simplify"):
    return Job(id=title, source=source, company=company, title=title,
               locations=["New York, NY", "Chicago, IL"], url="https://x.com/apply",
               date_posted=int(NOW - 3 * 86400), terms=["Summer 2027"])


def test_build_row():
    r = sheets.build_row(job(), config.CONSULTING, "k1", NOW, "https://slack/p1")
    assert r["key"] == "k1"
    assert r["company"] == "Deloitte" and r["channel"] == "Consulting"
    assert r["location"] == "New York, NY; Chicago, IL"
    assert r["date_posted"] == time.strftime("%Y-%m-%d", time.gmtime(NOW - 3 * 86400))
    assert r["consulting_firm"] == "Deloitte"
    assert "Consulting firm" in r["tags"] and r["slack_url"] == "https://slack/p1"


def test_tags():
    assert "Healthcare company" in sheets.tags(job("Finance Intern", "Amgen"))
    assert "Well-known company" in sheets.tags(job("SWE Intern", "Google"))
    assert "Underclassmen" in sheets.tags(job("Sophomore Explore Intern", "Acme"))
    assert sheets.tags(job("Intern", "Tiny Co")) == []
    assert sheets.build_row(job("Intern", "Keysight"), config.TECH, "k", NOW, None)["consulting_firm"] == ""


class Session:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, json, timeout):
        self.calls.append(json)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        status, body = r
        return SimpleNamespace(status_code=status, content=b"x", json=lambda: body)


def test_send_rows_retries_then_succeeds():
    s = Session([ConnectionError("down"), (200, {"ok": True, "added": 1})])
    assert sheets.send_rows([{"key": "a"}], "https://script", "tok", session=s, sleep=lambda n: None)
    assert s.calls[0]["token"] == "tok" and s.calls[0]["rows"] == [{"key": "a"}]


def test_send_rows_bad_token_fails():
    s = Session([(200, {"ok": False, "error": "bad token"})] * 3)
    assert not sheets.send_rows([{"key": "a"}], "u", "t", session=s, sleep=lambda n: None)


def test_flush_queues_on_failure_and_resends(tmp_path):
    q = tmp_path / "queue.json"
    down = Session([ConnectionError("x")] * 3)
    assert not sheets.flush([{"key": "a"}], "u", "t", queue_path=str(q), session=down, sleep=lambda n: None)
    assert json.loads(q.read_text()) == [{"key": "a"}]
    up = Session([(200, {"ok": True, "added": 2})])
    assert sheets.flush([{"key": "b"}], "u", "t", queue_path=str(q), session=up, sleep=lambda n: None)
    assert [r["key"] for r in up.calls[0]["rows"]] == ["a", "b"]
    assert not q.exists()


def test_flush_skipped_without_config(tmp_path):
    assert sheets.flush([{"key": "a"}], None, None, queue_path=str(tmp_path / "q.json"))


def test_bot_collects_rows_only_for_posted_jobs(monkeypatch):
    posted, failed = job("Supply Chain Intern", "Google"), job("Clinical Intern", "Acme")
    monkeypatch.setattr(bot, "fetch_all", lambda p: ([posted, failed], 0, {"simplify"}))

    class Poster:
        last_permalink = None
        def post(self, channel, blocks, text):
            ok = "Supply" in text
            self.last_permalink = "https://slack/p" if ok else None
            return ok

    seen = {bot.source_marker("simplify"): int(NOW)}
    stats = bot.run_profile(config.PROFILES["intern"], seen, now=NOW, first_run=False,
                            dry_run=False, test_channel=None, poster=Poster(), max_posts=None)
    rows = stats["sheet_rows"]
    assert [r["role"] for r in rows] == ["Supply Chain Intern"]
    assert rows[0]["slack_url"] == "https://slack/p"
    assert rows[0]["key"] == state.dedup_keys(posted)[0]


def test_test_channel_posts_are_not_logged(monkeypatch):
    monkeypatch.setattr(bot, "fetch_all", lambda p: ([job("Supply Chain Intern", "Google")], 0, {"simplify"}))

    class Poster:
        last_permalink = "x"
        def post(self, *a): return True

    stats = bot.run_profile(config.PROFILES["intern"], {}, now=NOW, first_run=True, dry_run=False,
                            test_channel="bot-test", poster=Poster(), max_posts=5)
    assert stats["sheet_rows"] == []


def test_poster_saves_permalink():
    class Client:
        def chat_postMessage(self, **kw): return {"channel": "C1", "ts": "1.2"}
        def chat_getPermalink(self, channel, message_ts):
            assert (channel, message_ts) == ("C1", "1.2")
            return {"permalink": "https://ws.slack.com/archives/C1/p12"}

    p = SlackPoster(Client(), sleep=lambda s: None)
    assert p.post("c", [], "t") and p.last_permalink.endswith("/p12")


def test_smaller_tech_business_companies_go_to_sheet_only(monkeypatch):
    big = job("Software Engineer Intern", "Google")
    small = job("Software Engineer Intern II", "Tiny Startup")          # major city, small co
    small_biz = job("Finance Intern", "Local Credit Union")
    health = job("Clinical Research Intern", "Small Clinic LLC")        # other channels: all
    consult = job("Consulting Intern", "Plante Moran")
    jobs = [big, small, small_biz, health, consult]
    monkeypatch.setattr(bot, "fetch_all", lambda p: (jobs, 0, {"simplify"}))
    posts = []

    class Poster:
        last_permalink = "https://slack/p"
        def post(self, channel, blocks, text):
            posts.append(text.split(" — ")[0])
            return True

    seen = {bot.source_marker("simplify"): int(NOW)}
    stats = bot.run_profile(config.PROFILES["intern"], seen, now=NOW, first_run=False,
                            dry_run=False, test_channel=None, poster=Poster(), max_posts=None)
    assert sorted(posts) == sorted([
        "[Internship] Software Engineer Intern", "[Internship] Clinical Research Intern",
        "[Internship] Consulting Intern"])
    assert stats["sheet_only"] == 2
    roles = {r["role"]: r for r in stats["sheet_rows"]}
    assert set(roles) == {"Software Engineer Intern", "Software Engineer Intern II", "Finance Intern",
                          "Clinical Research Intern", "Consulting Intern"}
    assert roles["Software Engineer Intern II"]["slack_url"] == ""
    assert all(any(k in seen for k in state.dedup_keys(j)) for j in jobs)  # nothing re-sent


def test_sheet_only_jobs_skip_the_slack_cap(monkeypatch):
    monkeypatch.setattr(config, "MAX_POSTS_PER_CHANNEL", 1)
    jobs = [job(f"Data Analyst Intern {i}", f"Small Co {i}") for i in range(5)]
    monkeypatch.setattr(bot, "fetch_all", lambda p: (jobs, 0, {"simplify"}))

    class Poster:
        last_permalink = None
        def post(self, *a): raise AssertionError("should not post")

    stats = bot.run_profile(config.PROFILES["intern"], {bot.source_marker("simplify"): int(NOW)},
                            now=NOW, first_run=False, dry_run=False, test_channel=None,
                            poster=Poster(), max_posts=None)
    assert stats["sheet_only"] == 5 and len(stats["sheet_rows"]) == 5 and stats["overflow"] == 0
