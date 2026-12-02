import pytest

from slack_post import build_message, format_terms
from sources import Job, terms_from_title
from sources.simplify import parse as parse_simplify


@pytest.mark.parametrize("title,expected", [
    ("AI & Internal Tools Software Engineer - Summer Internship 2027", ["Summer 2027"]),
    ("2027 Internship, Spring - Data Analytics & CRM", ["Spring 2027"]),
    ("Business Analyst, Summer 2027 (Co-op/Internship) - 8 Months", ["Summer 2027"]),
    ("Intern - Business Control (Spring 2027)", ["Spring 2027"]),
    ("Software Engineering Intern (2027)", ["2027"]),
    ("Pharmacy Services Data Analytics Undergraduate Summer Intern", ["Summer"]),
    ("Autumn Analyst Intern 2026", ["Fall 2026"]),
    ("Spring/Summer 2027 Research Intern", ["Spring/Summer 2027"]),
    ("Business Analyst Intern", []),
])
def test_terms_from_title(title, expected):
    assert terms_from_title(title) == expected


def _listing(**kw):
    base = dict(id="1", company_name="Acme", title="Analyst Intern", active=True,
                is_visible=True, locations=["NYC"], url="u", date_posted=1,
                category="Software", degrees=[], terms=["Summer 2027"])
    base.update(kw)
    return base


def test_simplify_uses_terms_field_then_title():
    [a] = parse_simplify([_listing()])
    assert a.terms == ["Summer 2027"]
    [b] = parse_simplify([_listing(terms=["N/A"], title="Fall 2026 Co-op")])
    assert b.terms == ["Fall 2026"]
    [c] = parse_simplify([_listing(terms=["N/A"])])
    assert c.terms == []


def test_term_field_in_message():
    j = Job(id="1", source="simplify", company="A", title="T", locations=["NYC"],
            url="https://x", date_posted=None, terms=["Summer 2027", "Fall 2027"])
    blocks, _ = build_message(j, "tech")
    assert blocks[1]["fields"][3]["text"] == "*Term*\nSummer 2027, Fall 2027"
    assert format_terms([]) == "Not listed"
    assert format_terms(["a", "b", "c", "d"]) == "a, b, c +1 more"
