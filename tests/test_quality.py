"""Good-company exception, extra cities and the low-quality filter."""
import time

import pytest

import bot
import config
from filters import is_good_company, location_in_major_area, reject_reason
from sources import Job

NOW = time.time()


def job(title, company="Acme", locs=("Madison, WI",)):
    return Job(id=title + company, source="simplify", company=company, title=title,
               locations=list(locs), url="https://x.com", date_posted=int(NOW))


@pytest.mark.parametrize("company,good", [
    ("Google LLC", True), ("Amazon Web Services", True), ("The Home Depot", True),
    ("JPMorgan Chase & Co.", True), ("Lockheed Martin Corporation", True),
    ("Lowe's", True), ("GE Aerospace", True), ("Goldman Sachs & Co. LLC", True),
    ("Big Apple Roofing", False), ("Boxed Inc", False), ("Genesis Health", False),
    ("Enerpac Tool Group", False), ("Moog", False),
])
def test_good_company_matching(company, good):
    assert is_good_company(company) is good


def test_good_company_or_good_city():
    jobs = [
        job("Software Engineer Intern", "Lockheed Martin", ["Moorestown, NJ"]),  # good company
        job("Software Engineer Intern", "Tiny Startup", ["Austin, TX"]),        # good city
        job("Software Engineer Intern", "Enerpac", ["Milwaukee, WI"]),          # neither
        job("Finance Intern", "Goldman Sachs", ["Salt Lake City, UT"]),         # good company
    ]
    out = {(c.job.company): c for c in bot.evaluate(jobs, NOW)}
    assert out["Lockheed Martin"].category == config.TECH
    assert out["Tiny Startup"].category == config.TECH
    assert out["Enerpac"].reject_reason == "outside major areas"
    assert out["Goldman Sachs"].category == config.BUSINESS


@pytest.mark.parametrize("loc", ["Atlanta, GA", "Denver, CO", "Boulder, CO", "Harrison, NJ"])
def test_added_cities(loc):
    assert location_in_major_area(loc)


@pytest.mark.parametrize("title,company,low", [
    ("Executive Assistant (Unpaid Internship)", "POZzlePiece", True),
    ("Public Relations Intern (Volunteer)", "Alliance", True),
    ("Volunteer Internship - Events", "Food Bank", True),
    ("Advocacy, Outreach, and Volunteer Engagement Intern", "AARP", False),
    ("Sales Intern - Commission Based", "Roofing Co", True),
    ("Door-to-Door Sales Intern", "Pest Co", True),
    ("FWS Student Worker III, Off Campus", "DeVry University", True),
    ("Federal Work-Study Assistant", "UC Berkeley", True),
    ("Software Engineer Intern", "Revature", True),
    ("Data Analyst Intern", "Robert Half International", True),
    ("Intern - Business Systems", "Hays Electrical Services", False),
    ("Sales Intern", "Salesforce", False),
    ("Volunteer Program Analyst Intern", "Acme", False),
])
def test_low_quality(title, company, low):
    assert (reject_reason(job(title, company, ["New York, NY"]), NOW) == "low quality") is low
