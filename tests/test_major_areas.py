import time

import pytest

import bot
import config
from filters import location_in_major_area
from sources import Job

NOW = time.time()


@pytest.mark.parametrize("loc", [
    "San Francisco, CA", "SF", "South SF", "Bay Area", "Santa Clara, CALIFORNIA",
    "Irvine, CA, United States", "NYC", "New York, NY", "New York",
    "Brooklyn, New York, United States", "Seattle, WA", "Redmond, Washington",
    "Austin, TX", "Plano, Texas, United States", "Chicago, IL", "Evanston, IL",
    "Boston, MA", "Cambridge, Massachusetts", "Washington, DC",
    "Washington, D.C., United States", "Arlington, VA", "McLean, VA",
    "Jersey City, NJ", "Bethesda, MD", "Remote in USA", "Remote",
    "United States", "LA", "USA, CA, Los Angeles",
])
def test_major(loc):
    assert location_in_major_area(loc)


@pytest.mark.parametrize("loc", [
    "Madison, WI", "Sioux Falls, SD", "Danville, IL", "Little Rock, AR",
    "Rochester, MN", "Princeton, NJ", "MI-Detroit", "Columbus, OH",
    "Springfield, IL", "Cedar Rapids, IA",
])
def test_not_major(loc):
    assert not location_in_major_area(loc)


def job(title, locs):
    return Job(id=title, source="simplify", company="Acme", title=title,
               locations=locs, url="https://x.com", date_posted=int(NOW))


def test_only_tech_and_business_are_limited():
    tech = job("Software Engineer Intern", ["Madison, WI"])
    health = job("Clinical Research Intern", ["Madison, WI"])
    consult = job("Consulting Intern", ["Madison, WI"])
    multi = job("Software Engineer Intern II", ["Madison, WI", "Austin, TX"])
    out = {c.job.title: c for c in bot.evaluate([tech, health, consult, multi], NOW)}
    assert out["Software Engineer Intern"].reject_reason == "outside major areas"
    assert out["Clinical Research Intern"].category == config.HUMANITIES
    assert out["Consulting Intern"].category == config.CONSULTING
    assert out["Software Engineer Intern II"].category == config.TECH  # any location counts
