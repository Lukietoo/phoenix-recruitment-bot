from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from sources import speedyapply

FIX = Path(__file__).parent / "fixtures" / "speedyapply_README.md"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def jobs():
    return speedyapply.parse_readme(FIX.read_text(), now=NOW)


def test_parses_html_cells(jobs):
    j = jobs[0]
    assert j.company == "NVIDIA"
    assert j.title.startswith("Developer Relationship Management Intern")
    assert j.locations == ["Santa Clara, CA"]
    assert j.url.startswith("https://nvidia.wd5.myworkdayjobs.com/")
    assert j.date_posted == int(NOW - 2 * 86400)
    assert j.source == "speedyapply" and j.hint_category == config.TECH
    assert j.terms == ["Summer 2027"]


def test_tables_without_salary_column(jobs):
    assert len(jobs) == 17
    assert jobs[-1].company == "Tensordyne"  # "Other" section has no Salary column
    assert all(j.url.startswith("http") for j in jobs)


def test_quant_section_gets_business_hint():
    md = (
        "### Quant\n"
        "| Company | Position | Location | Salary | Posting | Age |\n|---|---|---|---|---|---|\n"
        '| <a href="https://x.com"><strong>Jane Street</strong></a> | Trading Intern | New York, NY '
        '| $200/hr | <a href="https://js.com/apply"><img alt="Apply"/></a> | 3d |\n'
    )
    [j] = speedyapply.parse_readme(md, now=NOW)
    assert (j.company, j.hint_category, j.url) == ("Jane Street", config.BUSINESS, "https://js.com/apply")


def test_missing_table():
    with pytest.raises(speedyapply.ParseError):
        speedyapply.parse_readme("# nothing\n")
