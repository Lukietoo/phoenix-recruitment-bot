"""DereC4 and underclassmen-opportunities adapters (saved README fixtures)."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from filters import location_is_us, reject_reason
from sources import derec, underclassmen

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def derec_jobs():
    return derec.parse_readme((FIX / "derec_README.md").read_text(), now=NOW)


@pytest.fixture
def under_jobs():
    return underclassmen.parse_readme((FIX / "underclassmen_README.md").read_text(), now=NOW)


def by(jobs, company, title_start=""):
    return next(j for j in jobs if j.company == company and j.title.startswith(title_start))


# --- DereC4 ---------------------------------------------------------------

def test_derec_basic_row(derec_jobs):
    assert len(derec_jobs) == 23
    j = derec_jobs[0]
    assert (j.company, j.title, j.locations) == ("7-Eleven", "Customer Insights Intern", ["Irving, TX"])
    assert j.url.startswith("https://my7elevenhr.wd12.myworkdayjobs.com/")
    assert j.source == "derec" and j.hint_category == config.TECH
    assert j.date_posted == int(NOW)  # "0d"


def test_derec_emoji_markers(derec_jobs):
    abbvie = by(derec_jobs, "AbbVie", "Biologics")
    assert abbvie.title == "Biologics Analytical R&D Intern - Multiple Teams"
    assert abbvie.degrees  # 🎓 -> advanced degree, so it's filtered out
    assert reject_reason(abbvie, NOW) == "advanced degree"
    assert by(derec_jobs, "Ericsson").title == "Cybersecurity Intern"


def test_derec_messy_locations(derec_jobs):
    assert by(derec_jobs, "Vizient").locations[:3] == ["Washington, DC", "Centennial, CO", "Remote in USA Edina, MN"]
    assert by(derec_jobs, "Moloco").locations == ["Menlo Park, CA"]
    assert by(derec_jobs, "Amentum", "Mechanical").locations in (["MI-Detroit"], ["TN-Tullahoma"])
    assert reject_reason(by(derec_jobs, "The Home Depot"), NOW) == "non-US"


def test_derec_ages():
    assert derec.parse_age("12d", NOW) == int(NOW - 12 * 86400)
    assert derec.parse_age("1mo", NOW) == int(NOW - 30 * 86400)
    assert derec.parse_age("N/A", NOW) is None
    assert derec.parse_age("Date unknown", NOW) is None


def test_derec_location_splitting():
    assert derec.parse_locations("Framingham, MA, Atlanta, GA") == ["Framingham, MA", "Atlanta, GA"]
    assert derec.parse_locations("Dallas, TX, United States") == ["Dallas, TX, United States"]
    assert derec.parse_locations("2 Locations") == []


@pytest.mark.parametrize("loc", ["MI-Detroit", "AZ Scottsdale", "Fort Mill, SC US",
                                 "70900-USA7900 VS USA_TWINSBURG-OH", "Santa Clara, CALIFORNIA"])
def test_extra_us_location_formats(loc):
    assert location_is_us(loc)


def test_derec_reads_past_divider_comments():
    md = (
        "| Company | Role | Location | Age |\n| --- | --- | --- | --- |\n"
        "| A | [One](https://a.com/1) | Austin, TX | 0d |\n"
        "\n<!-- DerexXD 0d divider -->\n\n"
        "| B | [Two](https://b.com/2) | Boston, MA | 1d |\n"
        "\n<!-- End of DerexXD divider 1 -->\n\n# Star history\n| x | y |\n"
    )
    assert [j.title for j in derec.parse_readme(md, now=NOW)] == ["One", "Two"]


def test_derec_missing_table():
    with pytest.raises(derec.ParseError):
        derec.parse_readme("# nothing\n")


# --- underclassmen-opportunities ------------------------------------------

def test_under_internship_row(under_jobs):
    j = by(under_jobs, "NVIDIA", "Ignite — Software")
    assert j.title == "Ignite — Software Engineering, Summer 2027"
    assert j.locations == ["Santa Clara, CA"]
    assert j.url.startswith("https://nvidia.wd5.myworkdayjobs.com/")
    assert j.date_posted == int(datetime(2026, 10, 13, tzinfo=timezone.utc).timestamp())
    assert j.terms == ["Summer 2027"]
    assert j.hint_category is None  # internships are sorted by keywords


def test_under_programs_get_programs_hint(under_jobs):
    j = by(under_jobs, "Girls Who Invest")
    assert j.title == "GWI Scholars Program"
    assert j.hint_category == config.PROGRAMS


def test_under_skips_scholarship_sections(under_jobs):
    companies = {j.company for j in under_jobs}
    assert "Stanford University" not in companies       # Scholarships
    assert "Jack Kent Cooke Foundation" not in companies  # Rising Freshmen
    assert "Tennessee" not in companies                  # State grants


def test_under_multi_city_location(under_jobs):
    bae = by(under_jobs, "BAE Systems")
    assert any(location_is_us(l) for l in bae.locations)


def test_under_location_cleanup():
    assert underclassmen.parse_locations("Alpharetta, GA — Atlanta office") == ["Alpharetta, GA"]
    assert location_is_us("U.S. academic/national laboratories")


def test_under_clean_title():
    assert underclassmen.clean_title(
        "Freshman Internship — Summer 2027 (Complete Freshman Year) — Deadline: None"
    ) == "Freshman Internship — Summer 2027"
