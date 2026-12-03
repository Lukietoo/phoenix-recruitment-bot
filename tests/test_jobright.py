from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from sources.jobright import ParseError, parse_date, parse_readme

FIXTURE = Path(__file__).parent / "fixtures" / "jobright_consultant_README.md"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def jobs():
    return parse_readme(FIXTURE.read_text(), hint_category=config.CONSULTING, now=NOW)


def by_title(jobs, title):
    return next(j for j in jobs if j.title == title)


def test_parses_rows(jobs):
    assert len(jobs) > 15
    first = jobs[0]
    assert first.company == "Orlin Circle"
    assert first.title == "Technical Sales & Consulting Intern"
    assert first.url.startswith("https://jobright.ai/jobs/info/6b1059232359c0f0a54eaa70")
    assert first.id == "6b1059232359c0f0a54eaa70"
    assert first.locations == ["Eden Prairie, MN, United States"]
    assert first.source == "jobright"
    assert first.hint_category == config.CONSULTING


def test_continuation_row_reuses_company_and_merges_locations(jobs):
    aecom = by_title(jobs, "Consulting Services Intern")
    assert aecom.company == "AECOM"
    assert aecom.locations == ["Chicago, IL, United States", "Los Angeles, CA, United States"]
    # a "↳" row with a different title gets the company from the row above
    esri = by_title(jobs, "Professional Services and Consulting Internship")
    assert esri.company == "Esri"


def test_dates(jobs):
    dec2 = datetime(2026, 12, 2, tzinfo=timezone.utc).timestamp()
    assert jobs[0].date_posted == dec2


def test_parse_date_rolls_back_a_year():
    assert parse_date("Dec 31", now=NOW) == datetime(2025, 12, 31, tzinfo=timezone.utc).timestamp()
    assert parse_date("Nov 28", now=NOW) == datetime(2026, 11, 28, tzinfo=timezone.utc).timestamp()
    assert parse_date("garbage", now=NOW) is None


def test_html_entities_and_escaped_pipes():
    md = (
        "| Company | Job Title | Location | Work Model | Date Posted |\n"
        "| ----- | --------- | --------- | ---- | ------- |\n"
        "| **[AT&amp;T](https://att.com)** | **[Finance &amp; Strategy \\| Intern]"
        "(https://jobright.ai/jobs/info/abc123?x=1)** | Dallas, TX, United States | On Site | Dec 01 |\n"
    )
    [j] = parse_readme(md, now=NOW)
    assert j.company == "AT&T"
    assert j.title == "Finance & Strategy | Intern"
    assert j.id == "abc123"


def test_missing_table_raises():
    with pytest.raises(ParseError):
        parse_readme("# nothing here\n")


def test_job_in_several_repos_keeps_the_useful_hint():
    row = ("| Company | Job Title | Location | Work Model | Date Posted |\n"
           "| --- | --- | --- | --- | --- |\n"
           "| **[Menards](https://m.com)** | **[Management Internship](https://jobright.ai/jobs/info/abc)** "
           "| Eau Claire, WI, United States | On Site | Dec 01 |\n")

    class Resp:
        text = row
        def raise_for_status(self): pass

    class Session:
        def get(self, url, timeout): return Resp()

    from sources import jobright
    [j] = jobright.fetch({"2026-Public-Sector-Internship": config.DROP,
                          "2026-Management-Internship": config.BUSINESS}, session=Session())
    assert j.hint_category == config.BUSINESS
