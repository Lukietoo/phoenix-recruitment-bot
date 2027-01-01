"""The same job listed under a short and a long company name ("Navy Federal"
vs "Navy Federal Credit Union") posts once. seen.json on Dec 29 had 902
title+city pairs recorded under two such names."""
import pytest

import state
from tests.test_bot import job, run


@pytest.mark.parametrize("short,long", [
    ("Navy Federal", "Navy Federal Credit Union"),
    ("Anduril", "Anduril Industries"),
    ("General Dynamics", "General Dynamics Mission Systems"),
    ("Lowe's", "Lowe's Companies"),
])
def test_same_run_variants_post_once(monkeypatch, short, long):
    a = job("Clinical Research Intern", long)
    b = job("Clinical Research Intern", short, loc="New York, NY, United States", source="jobright")
    _, poster = run(monkeypatch, [a, b], {})
    assert len(poster.posts) == 1


def test_variant_seen_in_earlier_run_is_not_posted(monkeypatch):
    seen = {}
    first = job("Clinical Research Intern", "Veeam Software")
    _, poster = run(monkeypatch, [first], seen)
    assert len(poster.posts) == 1
    later = job("Clinical Research Intern", "Veeam", source="jobright")
    _, poster = run(monkeypatch, [later], seen)
    assert poster.posts == []
    # its own keys are recorded, so it stays known after the first copy ages out
    assert all(k in seen for k in state.dedup_keys(later))


def test_variant_of_filtered_out_job_is_not_posted(monkeypatch):
    seen = {}
    old = job("Clinical Research Intern", "Veeam Software", age_days=40)  # too old: rejected
    run(monkeypatch, [old], seen)
    later = job("Clinical Research Intern", "Veeam", source="jobright")
    _, poster = run(monkeypatch, [later], seen)
    assert poster.posts == []


@pytest.mark.parametrize("a,b", [
    ("Bain", "Bain Capital"),              # consulting firm vs its PE look-alike
    ("Meta", "Metanoia"),                  # a prefix of the letters, not a word
    ("Goldman Sachs", "Morgan Stanley"),
])
def test_different_companies_still_post(monkeypatch, a, b):
    _, poster = run(monkeypatch, [job("Clinical Research Intern", a), job("Clinical Research Intern", b)], {})
    assert len(poster.posts) == 2


def test_different_title_or_city_still_posts(monkeypatch):
    jobs = [job("Clinical Research Intern", "Anduril Industries"),
            job("Clinical Nursing Intern", "Anduril"),
            job("Clinical Research Intern", "Anduril", loc="Austin, TX")]
    _, poster = run(monkeypatch, jobs, {})
    assert len(poster.posts) == 3


def test_company_variant_rule():
    assert state.company_variant("navy federal", "navy federal credit union")
    assert state.company_variant("anduril industries", "anduril")
    assert not state.company_variant("meta", "metanoia")
    assert not state.company_variant("bain", "bain capital")
