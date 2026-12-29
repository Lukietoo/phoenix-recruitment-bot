import time

import pytest

from filters import (is_advanced_degree_only, location_is_us, reject_reason,
                     title_is_advanced_degree_only)
from sources import Job

NOW = time.time()


def job(locations=("New York, NY",), title="Intern", source="jobright",
        degrees=(), age_days=1):
    return Job(id="x", source=source, company="Acme", title=title,
               locations=list(locations), url="u",
               date_posted=None if age_days is None else int(NOW - age_days * 86400),
               degrees=list(degrees))


@pytest.mark.parametrize("loc", [
    "New York, NY", "NYC", "SF", "South SF", "LA", "Remote in USA",
    "United States", "Chicago, IL, United States", "California", "Washington",
    "USA - NJ - Camden, US", "San Jose", "New York", "Southfield, Michigan, United States",
    "Washington, D.C., United States", "Remote",
])
def test_us_locations(loc):
    assert location_is_us(loc)


@pytest.mark.parametrize("loc", [
    "Toronto, ON, Canada", "Cambridge, UK", "London, ON, Canada", "Remote in UK",
    "Remote in Canada", "Singapore", "Zürich, Switzerland", "Brisbane QLD, Australia",
    "Ontario", "Hong Kong", "Montréal, Quebec, Canada", "Drosdick Hall",
])
def test_non_us_locations(loc):
    assert not location_is_us(loc)


def test_keep_if_any_location_is_us():
    assert reject_reason(job(["Toronto, ON, Canada", "Seattle, WA"]), NOW) is None
    assert reject_reason(job(["Toronto, ON, Canada", "London, UK"]), NOW) == "non-US"


@pytest.mark.parametrize("title,advanced", [
    ("Data Science Intern (PhD)", True),
    ("MBA Summer Associate", True),
    ("Master's Intern, Finance", True),
    ("Research Intern - MS or PhD", True),
    ("Software Intern (Graduate)", True),
    ("Consulting & Analytics, MBA Intern - Summer 2027", True),
    ("Software Engineer Intern - BS or MS", False),
    ("ML Intern - BS/MS/PhD", False),
    ("ML Intern - B.S./M.S./Ph.D.", False),
    ("Research Intern (B.A. or Master's)", False),
    ("Research Intern — B.S. or PhD", False),
    ("Summer Associate (M.B.A.)", True),
    ("PhD Intern, BSA team", True),
    ("Analytics Consulting Internship (Undergraduate)", False),
    ("Software Engineer Intern", False),
])
def test_jobright_degree_titles(title, advanced):
    assert title_is_advanced_degree_only(title) is advanced


def test_simplify_degrees():
    assert is_advanced_degree_only(job(source="simplify", degrees=["Master's", "PhD"]))
    assert not is_advanced_degree_only(job(source="simplify", degrees=["Bachelor's", "Master's"]))
    assert not is_advanced_degree_only(job(source="simplify", degrees=[]))
    assert reject_reason(job(source="simplify", degrees=["PhD"]), NOW) == "advanced degree"


def test_age():
    assert reject_reason(job(age_days=13), NOW) is None
    assert reject_reason(job(age_days=15), NOW) == "too old"
    assert reject_reason(job(age_days=None), NOW) is None
