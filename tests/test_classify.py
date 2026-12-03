import pytest

import config
from classify import classify, is_consulting_firm, target_categories
from sources import Job

P, T, B, C, H = (config.PROGRAMS, config.TECH, config.BUSINESS,
                 config.CONSULTING, config.HUMANITIES)


def job(title, company="Acme", hint=None, source="jobright"):
    return Job(id="x", source=source, company=company, title=title,
               locations=["New York, NY"], url="https://example.com",
               date_posted=None, hint_category=hint)


# Real titles seen in the feeds (plus the examples from the spec).
CASES = [
    ("Medical Imaging Intern", "GE HealthCare", None, H),
    ("Associate Data Solutions Consultant Intern", "Klick", None, C),
    ("Supply Chain Intern", "Albertsons Companies", None, B),
    ("Embedded Software Engineer Intern", "Acme Robotics", None, T),
    ("Embedded Software Engineer Intern", "Medtronic", None, H),  # healthcare company
    ("Intern, Structure-Based Drug Discovery (BS)", "Genentech", None, H),
    ("Strategy Analyst Intern", "Deloitte", None, C),
    ("Business Analyst Intern", "McKinsey & Company", None, C),
    ("Technology Consulting Intern", "Accenture", None, C),
    ("Software Engineer Intern", "Deloitte", None, T),          # clearly tech
    ("Private Equity Intern", "Bain Capital", None, B),         # not Bain & Co
    ("Summer Analyst Intern - Multiple Teams", "Goldman Sachs", T, B),
    ("Explore Program Intern", "Microsoft", T, P),
    ("Summer 2027 FOX News Media Internship Program - Graphic Design", "Fox", None, T),
    ("Leadership Development Program Intern", "GE", None, P),
    ("AI Solutions Engineer Intern - Global Operations", "Rivian", T, T),
    ("Enterprise Software Asset Management Data Quality Intern", "General Dynamics", T, T),
    ("Quantum Computing Research Intern", "Booz Allen Hamilton", None, T),
    ("Payment Risk Intern", "Coinbase", None, B),
    ("Programs & Events Intern", "Middle East Institute", None, P),
    ("Product Manager Intern", "Megger", None, T),
    ("Marketing Strategy Intern", "Toll Brothers", None, B),
    ("Risk Consulting Intern", "United Educators", None, C),
    ("Valuation Consulting Summer Internship 2027", "Withum", None, C),
    ("Investment Banking Summer Analyst", "Evercore", None, B),
    ("Quantitative Trading Intern", "Jane Street", None, B),
    ("Spring Intern, Geopolitics and Foreign Policy Department", "CSIS", None, None),
    ("Electrical Engineer Intern", "Motorola Solutions", None, T),
    ("IT Intern - Summer 2027", "Scoular", None, T),
    ("Graphic Design Intern", "Nike", None, T),
    ("Clinical Research Intern", "Pfizer", None, H),
    ("Program Manager Intern", "Amazon", T, T),   # not the programs channel
    ("Federal Employee Program Developer Intern", "Arkansas Blue Cross", T, T),
    ("Research Intern", "MakerMaker", T, T),      # no keyword -> source hint
    ("Research Intern", "MakerMaker", None, P),   # no keyword, no hint
]


@pytest.mark.parametrize("title,company,hint,expected", CASES)
def test_classify(title, company, hint, expected):
    assert classify(job(title, company, hint)) == expected


def test_lowercase_it_is_not_tech():
    assert classify(job("Make it count Intern", hint=None)) == P


@pytest.mark.parametrize("company,expected", [
    ("Deloitte Consulting LLP", True),
    ("L.E.K. Consulting", True),
    ("EY", True),
    ("Ernst & Young LLP", True),
    ("PwC Strategy&", True),
    ("Booz Allen Hamilton", True),
    ("ZS Associates", True),
    ("Bain Capital", False),
    ("Putnam Investments", False),
    ("Keyence", False),     # contains "ey" but not as a word
    ("Huron Valley Sinai Hospital", False),
])
def test_consulting_firm_matching(company, expected):
    assert is_consulting_firm(company) is expected


def test_sponsor_also_posts_to_consulting(monkeypatch):
    monkeypatch.setattr(config, "SPONSORS", ["Capital One"])
    j = job("Software Engineer Intern", "Capital One")
    assert target_categories(j, T) == [T, C]
    assert target_categories(j, C) == [C]
    assert target_categories(job("Analyst", "Other Co"), B) == [B]


# --- healthcare channel: healthcare companies + health roles only ---------

@pytest.mark.parametrize("title,company,hint,expected", [
    ("Software Engineer Intern", "Amgen", T, H),          # every role at a healthcare co
    ("Finance Intern", "Gilead Sciences", None, H),
    ("Marketing Intern", "Abbott Laboratories", None, H),
    ("Data Engineer Intern", "UnitedHealth Group", T, H),
    ("Strategy Consulting Intern", "Pfizer", None, C),    # consulting still wins
    ("Software Engineer Intern", "Vertex Inc.", T, T),    # tax software, not Vertex Pharma
    ("Clinical Research Intern", "Small Clinic LLC", None, H),  # health title anywhere
    ("Health Policy Intern", "Think Tank", None, H),
    ("Legal Intern", "Law Firm LLP", None, None),         # dropped
    ("Summer Law Clerk", "Law Firm", config.DROP, None),
    ("Arts & Culture Intern", "Cartier", None, None),
    ("Legal Operations Intern", "Acme", None, B),         # other keywords still count
    ("Recreation Intern", "NC Dept", config.DROP, None),
    ("HTM - Intern - Rochester", "Mayo Clinic", config.DROP, H),
    ("Intern- Corporate Contracting", "MaineHealth", None, H),   # health in the name
    ("Student Internship / Prevention", "Chestnut Health Systems", None, H),
    ("Marketing Intern", "Healthy Snacks Co", None, B),          # "healthy" doesn't count
    ("Investment Intern", "Acme Wealth Management", None, B),
])
def test_healthcare_channel(title, company, hint, expected):
    assert classify(job(title, company, hint)) == expected
