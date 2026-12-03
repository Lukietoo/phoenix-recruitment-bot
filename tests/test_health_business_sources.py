"""notify-careers and biotech sources, plus health-channel routing."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from classify import classify
from sources import notify
from sources.simplify import parse as parse_listings

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def notify_jobs():
    return notify.parse_readme((FIX / "notify_README.md").read_text(), now=NOW)


@pytest.fixture
def biotech_jobs():
    data = json.loads((FIX / "biotech_listings.json").read_text())
    return parse_listings(data, source="biotech", category_hints={},
                          category_override=config.HUMANITIES)


def test_notify_rows(notify_jobs):
    assert len(notify_jobs) == 24
    j = notify_jobs[0]
    assert j.company == "AutoNation"
    assert j.title == "Finance Internship Summer 2027"
    assert j.url.startswith("https://autonation.wd5.myworkdayjobs.com/")
    assert j.date_posted == int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp())
    assert j.source == "notify" and j.hint_category == config.BUSINESS
    assert j.terms == ["Summer 2027"]


def test_notify_multi_location_and_continuation(notify_jobs):
    voya = next(j for j in notify_jobs if j.company == "Voya Financial")
    assert voya.locations == ["Atlanta, GA", "New York, NY"]
    gp = [j for j in notify_jobs if j.title.startswith("Georgia-Pacific Analyst Intern")]
    assert len(gp) >= 2 and len({j.company for j in gp}) == 1   # "↳" reuses company
    many = next(j for j in notify_jobs if j.locations and j.locations[0] == "Covington, KY")
    assert many.locations[1] == "Louisville, KY"
    assert len(many.locations) == 21  # from "<details><summary>21 locations</summary>..."


def test_notify_missing_table():
    with pytest.raises(notify.ParseError):
        notify.parse_readme("# nothing\n")


def test_biotech_parses_and_skips_inactive(biotech_jobs):
    assert len(biotech_jobs) == 5
    assert all(j.source == "biotech" for j in biotech_jobs)
    assert "Stryker" not in {j.company for j in biotech_jobs}


def test_biotech_routes_to_health_channel(biotech_jobs):
    # titles that keywords alone would send to business/tech go to health
    for j in biotech_jobs:
        assert classify(j) == config.HUMANITIES, j.title


def test_biotech_consulting_titles_still_go_to_consulting(biotech_jobs):
    j = biotech_jobs[0]
    j.title = "Commercial Strategy Intern"
    assert classify(j) == config.CONSULTING
