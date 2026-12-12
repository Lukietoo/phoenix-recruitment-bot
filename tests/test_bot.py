"""Dedup, state, posting flow and Slack formatting (no network)."""
import time
from types import SimpleNamespace

import pytest
from slack_sdk.errors import SlackApiError

import bot
import config
import state
from slack_post import SlackPoster, build_message, format_locations, format_posted
from sources import Job

NOW = time.time()
PROFILE = config.PROFILES["intern"]


def job(title, company="Google", loc="New York, NY", source="simplify", age_days=1, **kw):
    return Job(id=title, source=source, company=company, title=title, locations=[loc],
               url=f"https://example.com/{title.replace(' ', '-')}",
               date_posted=int(NOW - age_days * 86400), **kw)


class FakePoster:
    def __init__(self, fail_titles=()):
        self.posts = []
        self.fail_titles = set(fail_titles)

    def post(self, channel, blocks, text):
        ok = not any(t in text for t in self.fail_titles)
        self.posts.append((channel, text, ok))
        return ok


def job_keys(seen):
    return {k: v for k, v in seen.items() if not k.startswith("__source__|")}


def run(monkeypatch, jobs, seen, first_run=False, poster=None, known_sources=None, **kw):
    """Run one profile. Unless first_run, every source counts as already read
    (pass known_sources to pretend only some were)."""
    if not first_run:
        for src in (known_sources if known_sources is not None else {j.feed_name for j in jobs}):
            seen.setdefault(bot.source_marker(src), int(NOW))
    monkeypatch.setattr(bot, "fetch_all",
                        lambda profile: (jobs, 0, {j.feed_name for j in jobs}))
    poster = poster or FakePoster()
    args = dict(now=NOW, first_run=first_run, dry_run=False, test_channel=None,
                poster=poster, max_posts=None)
    args.update(kw)
    stats = bot.run_profile(PROFILE, seen, **args)
    return stats, poster


def test_dedup_key_matches_across_sources():
    a = job("Business Analyst Intern", "McKinsey & Company", "New York, NY")
    b = job("Business Analyst Intern", "McKinsey & Company, Inc.",
            "New York, NY, United States", source="jobright")
    assert state.dedup_key(a) == state.dedup_key(b)


@pytest.mark.parametrize("simplify_locs,jobright_loc", [
    (["NYC"], "New York, NY, United States"),
    (["Austin, TX"], "Austin, Texas, United States"),
    (["Seattle, WA", "SF"], "San Francisco, CA, United States"),  # not first
])
def test_cross_source_duplicates_post_once(monkeypatch, simplify_locs, jobright_loc):
    s = job("Data Scientist Intern")
    s.locations = simplify_locs
    j = job("Data Scientist Intern", loc=jobright_loc, source="jobright")
    _, poster = run(monkeypatch, [s, j], {})
    assert len(poster.posts) == 1


def test_seen_on_any_location_counts(monkeypatch):
    s = job("Data Scientist Intern")
    s.locations = ["Seattle, WA", "SF"]
    seen = {}
    bot.mark_seen(seen, bot.Candidate(s, state.dedup_keys(s)), NOW)
    j = job("Data Scientist Intern", loc="San Francisco, CA, United States", source="jobright")
    _, poster = run(monkeypatch, [j], seen)
    assert poster.posts == []


def test_simplify_copy_wins(monkeypatch):
    s = job("Supply Chain Intern", source="simplify")
    j = job("Supply Chain Intern", loc="New York, NY, United States", source="jobright")
    _, poster = run(monkeypatch, [s, j], {})
    assert len(poster.posts) == 1


def test_first_run_seeds_and_posts_nothing(monkeypatch):
    seen = {}
    stats, poster = run(monkeypatch, [job("Supply Chain Intern"), job("PhD Intern",
                        degrees=["PhD"])], seen, first_run=True)
    assert poster.posts == []
    assert stats["seeded"] == 1
    assert len(job_keys(seen)) == 2  # filtered-out job is recorded too
    assert bot.source_marker("simplify") in seen


def test_posts_new_jobs_to_right_channel_and_marks_seen(monkeypatch):
    seen = {}
    old = job("Embedded Software Engineer Intern")
    seen[state.dedup_key(old)] = int(NOW)
    new = job("Supply Chain Intern")
    rejected = job("Supply Chain Intern", loc="Toronto, ON, Canada")
    _, poster = run(monkeypatch, [old, new, rejected], seen)
    assert [p[0] for p in poster.posts] == ["intern-business-finance-banking"]
    assert state.dedup_key(new) in seen
    assert state.dedup_key(rejected) in seen


def test_failed_post_stays_unseen(monkeypatch):
    seen = {}
    j = job("Supply Chain Intern")
    stats, _ = run(monkeypatch, [j], seen, poster=FakePoster(fail_titles=["Supply"]))
    assert stats["failed"] == 1
    assert state.dedup_key(j) not in seen


def test_cap_per_channel_oldest_first(monkeypatch):
    monkeypatch.setattr(config, "MAX_POSTS_PER_CHANNEL", 2)
    seen = {}
    jobs = [job(f"Supply Chain Intern {i}", age_days=i) for i in range(1, 5)]
    stats, poster = run(monkeypatch, jobs, seen)
    assert [p[1].split(" — ")[0] for p in poster.posts] == [
        "[Internship] Supply Chain Intern 4", "[Internship] Supply Chain Intern 3"]
    assert stats["overflow"] == 2
    assert state.dedup_key(jobs[0]) not in seen  # newest one waits for next run


def test_test_channel_redirects_and_leaves_seen_alone(monkeypatch):
    seen = {}
    stats, poster = run(monkeypatch, [job("Supply Chain Intern"), job("Clinical Intern")],
                        seen, first_run=True, test_channel="bot-test", max_posts=1)
    assert [p[0] for p in poster.posts] == ["bot-test"]
    assert seen == {}


def test_dry_run_posts_nothing(monkeypatch, capsys):
    seen = {}
    _, poster = run(monkeypatch, [job("Supply Chain Intern")], seen, dry_run=True)
    assert poster.posts == [] and job_keys(seen) == {}
    assert "intern-business-finance-banking: 1" in capsys.readouterr().out


def test_prune():
    seen = {"old": int(NOW - 91 * 86400), "new": int(NOW - 10 * 86400)}
    assert state.prune(seen, NOW) == {"new": seen["new"]}


def test_message_format():
    j = job("Strategy <Intern>", "A&B", age_days=3)
    j.locations = ["NYC", "SF", "LA", "Boston, MA", "Austin, TX"]
    j.url = "https://example.com/apply"
    blocks, text = build_message(j, config.CONSULTING, "Internship", now=NOW)
    assert blocks[0]["text"]["text"] == (
        "*<https://example.com/apply|[Internship] Strategy &lt;Intern&gt; — A&amp;B>*")
    fields = [f["text"] for f in blocks[1]["fields"]]
    assert fields[1] == "*Location*\nNew York, NY; San Francisco, CA; Los Angeles, CA +2 more"
    assert fields[2] == "*Date Posted*\n" + time.strftime("%m/%d/%y", time.gmtime(j.date_posted))
    assert blocks[2]["elements"][0]["url"] == j.url
    assert blocks[3]["elements"][0]["text"] == "Source: SimplifyJobs • Consulting"
    assert text.startswith("[Internship] Strategy <Intern> — A&B")
    assert format_posted(None) == "Unknown"
    assert format_locations([]) == "Unknown"


def _rate_limited():
    resp = SimpleNamespace(status_code=429, headers={"Retry-After": "7"},
                           get=lambda k, d=None: "ratelimited")
    return SlackApiError("ratelimited", resp)


def test_poster_retries_once_on_429():
    calls, sleeps = [], []

    class Client:
        def chat_postMessage(self, **kw):
            calls.append(kw)
            if len(calls) == 1:
                raise _rate_limited()

    poster = SlackPoster(Client(), sleep=sleeps.append)
    assert poster.post("c", [], "t") is True
    assert sleeps == [7] and len(calls) == 2
    assert calls[0]["unfurl_links"] is False


def test_poster_gives_up_after_second_429():
    class Client:
        def chat_postMessage(self, **kw):
            raise _rate_limited()

    assert SlackPoster(Client(), sleep=lambda s: None).post("c", [], "t") is False


def test_sponsor_cross_post_failure_does_not_duplicate_main_post(monkeypatch):
    monkeypatch.setattr(config, "SPONSORS", ["Acme"])

    class Poster(FakePoster):
        def post(self, channel, blocks, text):
            ok = channel != "intern-consulting"
            self.posts.append((channel, text, ok))
            return ok

    seen = {}
    j = job("Supply Chain Intern", "Acme")  # a sponsor, not on the good list
    stats, poster = run(monkeypatch, [j], seen, poster=Poster())
    assert [p[0] for p in poster.posts] == ["intern-business-finance-banking",
                                            "intern-consulting"]
    assert stats["failed"] == 1
    assert state.dedup_key(j) in seen


def test_new_source_is_read_quietly_once(monkeypatch):
    seen = {}
    old = job("Supply Chain Intern", source="simplify")
    added = job("Clinical Research Intern", source="underclassmen")
    stats, poster = run(monkeypatch, [old, added], seen, known_sources={"simplify"})
    assert [p[0] for p in poster.posts] == ["intern-business-finance-banking"]
    assert stats["seeded"] == 1
    assert state.dedup_key(added) in seen
    assert bot.source_marker("underclassmen") in seen
    # next run: the source is known, so its new jobs post normally
    newer = job("Medical Imaging Intern", source="underclassmen")
    _, poster = run(monkeypatch, [old, added, newer], seen)
    assert [p[1].split(" — ")[0] for p in poster.posts] == ["[Internship] Medical Imaging Intern"]


def test_failed_source_is_not_marked_read(monkeypatch):
    seen = {bot.source_marker("simplify"): int(NOW)}
    monkeypatch.setattr(bot, "fetch_all", lambda profile: ([job("Supply Chain Intern")], 1, {"simplify"}))
    bot.run_profile(PROFILE, seen, now=NOW, first_run=False, dry_run=False,
                    test_channel=None, poster=FakePoster(), max_posts=None)
    assert bot.source_marker("underclassmen") not in seen


def test_new_jobright_repo_is_read_quietly(monkeypatch):
    old = job("Supply Chain Intern", source="jobright")
    old.feed = "jobright/2026-Business-Analyst-Internship"
    added = job("HR Intern", source="jobright")
    added.feed = "jobright/2026-HR-Internship"
    seen = {}
    stats, poster = run(monkeypatch, [old, added], seen,
                        known_sources={"jobright/2026-Business-Analyst-Internship"})
    assert [p[1].split(" — ")[0] for p in poster.posts] == ["[Internship] Supply Chain Intern"]
    assert stats["seeded"] == 1 and state.dedup_key(added) in seen


def test_date_posted_is_a_real_date():
    from datetime import datetime, timezone
    from slack_post import format_date
    assert format_date(datetime(2026, 12, 3, 15, tzinfo=timezone.utc).timestamp()) == "12/03/26"
    assert format_date(None) == "Unknown"
