"""Regression tests for the cleanup pass (odd titles, terms, duplicates)."""
import json
import time
from datetime import datetime, timezone

import pytest

import bot
import config
import state
from classify import classify
from filters import reject_reason, title_is_advanced_degree_only
from slack_post import build_message, format_locations
from sources import Job, clean_text, is_past_term, normalize

DEC_2026 = datetime(2026, 12, 2, tzinfo=timezone.utc).timestamp()
NOW = time.time()


def job(title, company="Acme", **kw):
    base = dict(id=title, source="jobright", company=company, title=title,
                locations=["New York, NY"], url="https://example.com/x",
                date_posted=int(NOW))
    base.update(kw)
    return Job(**base)


@pytest.mark.parametrize("raw,clean", [
    ("Supply Chain AI Intern \\[Summer 2027\\]", "Supply Chain AI Intern [Summer 2027]"),
    ("🌈Executive Assistant Intern", "Executive Assistant Intern"),
    ("Data  Intern 🛂 ", "Data Intern"),
    ("R\\&D Intern", "R&D Intern"),
    ("Software Developer Intern ⏳", "Software Developer Intern"),
])
def test_clean_text(raw, clean):
    assert clean_text(raw) == clean


@pytest.mark.parametrize("term,past", [
    ("Summer 2026", True), ("Spring 2026", True), ("Fall 2025", True),
    ("Fall 2026", False), ("Winter 2026", False), ("Summer 2027", False),
    ("2026", False), ("Summer", False),
])
def test_past_terms(term, past):
    assert is_past_term(term, DEC_2026) is past


def test_normalize_drops_past_term_and_falls_back_to_title():
    j = normalize(job("Analyst Intern - Summer 2027", terms=["Summer 2026"]), DEC_2026)
    assert j.terms == ["Summer 2027"]
    j = normalize(job("Analyst Intern", terms=["Summer 2026"]), DEC_2026)
    assert j.terms == []


@pytest.mark.parametrize("title,tech", [
    ("Enterprise Cybersecurity Execution Intern", True),
    ("University - 2027 Summer Games Cyber Security Intern - McLean, VA", True),
])
def test_cyber_at_consulting_firm_is_tech(title, tech):
    assert classify(job(title, "Booz Allen Hamilton")) == config.TECH


def test_cyber_operations_is_tech_not_business():
    assert classify(job("2027 Defensive Cyber Operations Undergrad Intern")) == config.TECH


def test_program_support_is_not_programs():
    assert classify(job("Data Analytics and Program Support Intern")) != config.PROGRAMS


@pytest.mark.parametrize("title,advanced", [
    ("Animal Law and Policy Institute LLM Fellow", True),
    ("Summer Law Clerk Program", True),
    ("2L Summer Associate", True),
    ("JD Summer Intern", True),
    ("PharmD Intern", True),
    ("JD Edwards Developer Intern", False),
    ("Legal Intern", False),
    ("Pre-Law Undergraduate Intern", False),
])
def test_law_school_roles(title, advanced):
    assert title_is_advanced_degree_only(title) is advanced


@pytest.mark.parametrize("title,drop", [
    ("Paid Marketing & Customer Engagement – Full-Time Early Career", True),
    ("Full-Time Summer Intern", False),
    ("Full Time Co-op, Spring 2027", False),
    ("Marketing Intern", False),
])
def test_full_time_jobs_dropped(title, drop):
    assert (reject_reason(job(title), NOW) == "not an internship") is drop


def test_location_shorthands_spelled_out():
    assert format_locations(["LA", "NYC", "Boston, MA"]) == \
        "Los Angeles, CA; New York, NY; Boston, MA"


def test_slack_link_url_is_escaped():
    j = job("Intern", url="https://x.com/a|b c>")
    blocks, _ = build_message(j, config.TECH)
    assert "https://x.com/a%7Cb%20c%3E|" in blocks[0]["text"]["text"]


def test_long_listed_undated_job_is_not_reposted_after_prune():
    j = job("Undated Intern", date_posted=None)
    c = bot.Candidate(j, state.dedup_keys(j))
    old = NOW - 60 * 86400
    seen = {k: int(old) for k in c.keys}
    assert bot.refresh_seen(seen, [c], NOW) == len(c.keys)
    assert state.prune(seen, NOW + 60 * 86400)  # still there 120 days after first seen
    # recent keys are left alone (no needless seen.json churn)
    seen2 = {k: int(NOW - 86400) for k in c.keys}
    assert bot.refresh_seen(seen2, [c], NOW) == 0


def test_merge_seen_keeps_both_and_newest():
    a = {"x": 1, "both": 5}
    b = {"y": 2, "both": 9}
    assert state.merge_seen(a, b) == {"x": 1, "y": 2, "both": 9}


def test_merge_cli(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import subprocess, sys, pathlib, time
    # Recent timestamps: the merge also prunes keys older than SEEN_PRUNE_DAYS.
    a, b = int(time.time()) - 1, int(time.time())
    (tmp_path / "seen.json").write_text(json.dumps({"a": a}))
    (tmp_path / "other.json").write_text(json.dumps({"b": b}))
    root = pathlib.Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "state.py"), "merge", "other.json"],
                   check=True, cwd=tmp_path, env={"PYTHONPATH": str(root)})
    assert json.loads((tmp_path / "seen.json").read_text()) == {"a": a, "b": b}
