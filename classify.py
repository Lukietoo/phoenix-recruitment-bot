"""Sort a job into one of the 5 categories.

Rules are checked in order; the first match wins. Keyword matching is
whole-word and case-insensitive on the title (except IT/HR, which must be
uppercase so we don't match the word "it").

0. Company is a consulting firm -> consulting, unless the title is clearly tech
   0b. Single-industry sources (biotech) -> their category, unless consulting
1. programs
0c. Healthcare companies -> healthcare, every role, unless consulting
2. healthcare / medicine (health-titled roles anywhere)
3. consulting
4. business / finance / banking (skipped if the title is clearly tech)
5. cs / engineering / tech
6. legal / education / arts / policy with nothing else -> dropped (None)
7. fallback: the source's category hint (DROP = drop), otherwise programs
"""
import re

import config
from filters import is_healthcare_company
from sources import Job

# Each entry is a regex fragment matched as a whole word. Add "s?" for plurals.
KEYWORDS: list[tuple[str, list[str]]] = [
    (config.PROGRAMS, [
        r"fellowships?", r"fellows?", r"programs?", r"scholars?", r"rotational",
        r"apprentices?", r"apprenticeships?", r"leadership development",
        r"early careers?", r"explore", r"insight",
    ]),
    (config.HUMANITIES, [  # healthcare / medicine only
        r"health", r"healthcare", r"medical", r"medicine", r"clinical",
        r"patients?", r"pharma", r"pharmaceuticals?", r"pharmacy", r"biotech",
        r"biotechnology", r"bio", r"biology", r"biological", r"biomedical",
        r"bioinformatics", r"chemists?", r"chemistry", r"drug", r"drugs",
        r"therapeutics", r"nursing", r"hospitals?", r"life sciences?",
        r"epidemiology", r"genomics?", r"neuroscience", r"dental", r"physician",
        r"medtech", r"medical devices?", r"regulatory affairs",
    ]),
    (config.CONSULTING, [
        r"consult", r"consultants?", r"consulting", r"advisory", r"strategy",
    ]),
    (config.BUSINESS, [
        r"finance", r"financial", r"accounting", r"accountants?", r"audit",
        r"tax", r"banking", r"investments?", r"supply chain", r"procurement",
        r"sourcing", r"logistics", r"marketing", r"sales", r"operations?",
        r"business", r"business analysts?", r"business analytics",
        r"business development", r"corporate development", r"quant",
        r"quantitative", r"trading", r"traders?", r"risk", r"economics",
        r"private equity", r"venture capital", r"equity research",
        r"wealth management", r"asset management", r"real estate", r"treasury",
        r"credit", r"underwriting", r"actuarial", r"insurance",
        r"merchandising", r"brand", r"human resources", r"recruiting",
        r"talent acquisition", r"fp&a", r"summer analysts?",
    ]),
    (config.TECH, [
        r"software", r"engineers?", r"engineering", r"developers?", r"data",
        r"machine learning", r"ai", r"ml", r"artificial intelligence",
        r"hardware", r"product", r"design", r"designers?", r"swe", r"computer",
        r"computing", r"cyber", r"cybersecurity", r"security", r"cloud",
        r"devops", r"firmware", r"embedded", r"robotics", r"web",
        r"front[- ]?end", r"back[- ]?end", r"full[- ]?stack", r"analytics",
        r"scientists?", r"ux", r"ui", r"technology", r"technical", r"systems?",
        r"networks?", r"electrical", r"mechanical", r"semiconductors?", r"fpga",
        r"asic", r"automation", r"infrastructure", r"mobile", r"ios",
        r"android", r"gis",
    ]),
]

# Not a fit for any channel: humanities roles with nothing else going for
# them (legal, education, arts, policy...). Checked after every category
# above, so "Health Policy Intern" or "Legal Operations Intern" still post.
NO_FIT = re.compile(
    r"\b(policy|public sector|public affairs|government|nonprofit|non-profit|"
    r"education|museums?|arts?|legal|law|journalism|editorial|paralegal|"
    r"litigation|compliance|teaching|teacher|tutor|recreation|ministry)\b",
    re.I,
)

# Case-sensitive acronyms (so "it" the word doesn't match).
CASE_SENSITIVE = {
    config.BUSINESS: [r"HR"],
    config.TECH: [r"IT"],
}

# Phrases removed from the title before checking a category, because they
# contain that category's keyword but mean something else.
EXCLUDE_PHRASES = {
    config.PROGRAMS: [
        r"programs? (manager|management|analyst|coordinator|specialist|"
        r"assistant|associate|operations|engineer|engineering|lead|planning|"
        r"control|controls|integration|developers?|support|services|"
        r"administrator|administration)",
        r"IT programs?",
        # "2027 Internship Program: Brand Intern" is a normal internship
        r"(internship|intern|co-op) programs?",
    ],
    config.CONSULTING: [
        r"(marketing|content|brand|social media|digital marketing|product|"
        r"sales|go-to-market|gtm|communications|creative|media) strategy",
    ],
}

# Title is "clearly tech": overrides the consulting-firm rule, and wins over
# weak business words ("AI Solutions Engineer - Global Operations" is tech).
CLEARLY_TECH = re.compile(
    r"\b(software|developers?|swe|devops|full[- ]?stack|front[- ]?end|"
    r"back[- ]?end|engineers?|engineering|machine learning|data scientists?|"
    r"site reliability|firmware|embedded|computing|quantum|cyber\w*)\b",
    re.I,
)
_CONSULTY = re.compile(r"\b(consult\w*|advisory|strategy)\b", re.I)


def _word(fragment: str) -> str:
    return rf"(?<![A-Za-z0-9]){fragment}(?![A-Za-z0-9])"


_PATTERNS = {
    cat: re.compile("|".join(_word(f) for f in frags), re.I)
    for cat, frags in KEYWORDS
}
_CS_PATTERNS = {
    cat: re.compile("|".join(_word(f) for f in frags))
    for cat, frags in CASE_SENSITIVE.items()
}
_EXCLUDES = {
    cat: re.compile("|".join(_word(f) for f in frags), re.I)
    for cat, frags in EXCLUDE_PHRASES.items()
}


def normalize_company(name: str) -> str:
    s = name.lower().replace(".", "").replace(",", " ").replace("-", " ")
    s = re.sub(r"[^a-z0-9& ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _company_matches(company: str, names: list[str]) -> bool:
    norm = normalize_company(company)
    for n in names:
        n = normalize_company(n)
        if re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", norm):
            return True
    return False


def consulting_firm_name(company: str) -> str | None:
    """The firm's name from CONSULTING_FIRMS ("EY"), or None."""
    if _company_matches(company, config.CONSULTING_FIRM_EXCLUDES):
        return None
    for name, aliases in config.CONSULTING_FIRMS.items():
        if _company_matches(company, aliases):
            return name
    return None


def is_consulting_firm(company: str) -> bool:
    return consulting_firm_name(company) is not None


def is_sponsor(company: str) -> bool:
    return bool(config.SPONSORS) and _company_matches(company, config.SPONSORS)


def title_is_clearly_tech(title: str) -> bool:
    return bool(CLEARLY_TECH.search(title)) and not _CONSULTY.search(title)


def matches_category(title: str, category: str) -> bool:
    t = title
    if category in _EXCLUDES:
        t = _EXCLUDES[category].sub(" ", t)
    if category in _PATTERNS and _PATTERNS[category].search(t):
        return True
    return category in _CS_PATTERNS and bool(_CS_PATTERNS[category].search(t))


def classify(job: Job) -> str | None:
    """Category for the job, or None if it fits no channel (it's dropped)."""
    if is_consulting_firm(job.company) and not title_is_clearly_tech(job.title):
        return config.CONSULTING
    # Healthcare companies (Abbott, Amgen, Gilead...): every role goes to
    # healthcare, software and finance included, unless it's consulting.
    if job.category_override or is_healthcare_company(job.company):
        if matches_category(job.title, config.CONSULTING):
            return config.CONSULTING
        return job.category_override or config.HUMANITIES
    clearly_tech = title_is_clearly_tech(job.title)
    for category, _ in KEYWORDS:
        if category == config.BUSINESS and clearly_tech:
            continue
        if matches_category(job.title, category):
            return category
    if NO_FIT.search(job.title) or job.hint_category == config.DROP:
        return None
    if job.hint_category in config.CATEGORIES:
        return job.hint_category
    return config.PROGRAMS


def target_categories(job: Job, category: str) -> list[str]:
    """Categories to post to: the main one, plus consulting for sponsors."""
    cats = [category]
    if category != config.CONSULTING and is_sponsor(job.company):
        cats.append(config.CONSULTING)
    return cats
