"""All tunable settings live here: channels, sources, firm lists, limits."""

# ---------------------------------------------------------------------------
# Categories and channels
# ---------------------------------------------------------------------------
# Internal category keys. classify.py returns one of these.
PROGRAMS = "programs"
TECH = "tech"
BUSINESS = "business"
CONSULTING = "consulting"
HUMANITIES = "humanities"

CATEGORIES = [PROGRAMS, TECH, BUSINESS, CONSULTING, HUMANITIES]
# Source hint meaning "if no keyword rule matches, drop the job".
DROP = "drop"

# Human-readable labels used in the message context line.
CATEGORY_LABELS = {
    PROGRAMS: "Programs",
    TECH: "CS / Engineering / Tech",
    BUSINESS: "Business / Finance / Banking",
    CONSULTING: "Consulting",
    HUMANITIES: "Healthcare / Medicine",
}

# ---------------------------------------------------------------------------
# Profiles: one per job type. Sources are listed in priority order: when the
# same job is in several feeds, the copy from the earliest source is posted.
# A source added later is read quietly once (its current jobs are recorded,
# not posted), so adding a source never floods the channels.
# Full-time later = add a "fulltime" profile with its own sources and channels.
# ---------------------------------------------------------------------------
JOBRIGHT_INTERN_REPOS = {
    # repo name -> category hint
    "2026-Software-Engineer-Internship": TECH,
    "2026-Data-Analysis-Internship": TECH,
    "2026-Business-Analyst-Internship": BUSINESS,
    "2026-Consultant-Internship": CONSULTING,
    "2026-Product-Management-Internship": TECH,
    "2026-Marketing-Internship": BUSINESS,
    "2026-Design-Internship": TECH,
    "2026-Public-Sector-Internship": DROP,
    "2026-Account-Internship": BUSINESS,
    "2026-Management-Internship": BUSINESS,
    "2026-Sales-Internship": BUSINESS,
    "2026-HR-Internship": BUSINESS,
    "2026-Support-Internship": BUSINESS,
    # Legal / Education / Art only contribute roles that match a channel's
    # keywords (e.g. healthcare roles at Mayo Clinic); the rest are dropped.
    "2026-Legal-Internship": DROP,
    "2026-Education-Internship": DROP,
    "2026-Art-Internship": DROP,
    "2026-Engineer-Internship": TECH,
}

PROFILES = {
    "intern": {
        "label": "Internship",  # shown as "[Internship] ..." in posts
        "channels": {
            PROGRAMS: "intern-programs",
            TECH: "intern-cs-engineering-tech",
            BUSINESS: "intern-business-finance-banking",
            CONSULTING: "intern-consulting",
            HUMANITIES: "intern-humanities-healthcare-medicine",
        },
        "sources": [
            ("simplify", {
                "url": "https://raw.githubusercontent.com/SimplifyJobs/"
                       "Summer2027-Internships/dev/.github/scripts/listings.json",
            }),
            ("jobright", {"repos": JOBRIGHT_INTERN_REPOS}),
            # Removed 2026-12-11: the repo was deleted (404). Same listings.json
            # format as Simplify; uncomment if it comes back.
            # ("biotech", {
            #     "url": "https://raw.githubusercontent.com/vinaynarahari/"
            #            "Summer2027-Biotech-Internships/main/site/listings.json",
            #     "category_override": HUMANITIES,
            # }),
            ("notify", {
                "url": "https://raw.githubusercontent.com/notify-careers/"
                       "summer-2027-business-finance-internships-us/main/README.md",
            }),
            ("speedyapply", {"repos": {
                "2027-SWE-College-Jobs": TECH,
                "2027-AI-College-Jobs": TECH,
            }}),
            ("derec", {
                "url": "https://raw.githubusercontent.com/DereC4/"
                       "internships-and-newgrad/main/README.md",
            }),
            ("underclassmen", {
                "url": "https://raw.githubusercontent.com/cjxsez/"
                       "underclassmen-opportunities/main/README.md",
            }),
        ],
    },
}

ACTIVE_PROFILES = ["intern"]

# ---------------------------------------------------------------------------
# Firms
# ---------------------------------------------------------------------------
# Consulting firms: used only for sorting (rule 0 in classify.py).
# Each entry is a canonical name plus extra aliases. Matching is whole-word
# on a normalized company name (lowercase, punctuation removed).
CONSULTING_FIRMS = {
    "McKinsey": ["mckinsey"],
    "BCG": ["bcg", "boston consulting group"],
    "Bain": ["bain", "bain & company", "bain and company"],
    "Deloitte": ["deloitte"],
    "PwC": ["pwc", "pricewaterhousecoopers"],
    "EY": ["ey", "ernst & young", "ernst and young"],
    "KPMG": ["kpmg"],
    "Accenture": ["accenture"],
    "Oliver Wyman": ["oliver wyman"],
    "L.E.K.": ["lek", "lek consulting"],
    "Kearney": ["kearney", "at kearney"],
    "Booz Allen": ["booz allen"],
    "Strategy&": ["strategy&", "strategy &"],
    "Alvarez & Marsal": ["alvarez & marsal", "alvarez and marsal"],
    "ZS": ["zs", "zs associates"],
    "Guidehouse": ["guidehouse"],
    "Huron": ["huron consulting", "huron"],
    "Putnam": ["putnam associates", "putnam"],
    "Trinity Life Sciences": ["trinity life sciences"],
    "Clarion": ["clarion healthcare", "clarion"],
}

# Companies that share a name with a firm above but are not consulting firms.
CONSULTING_FIRM_EXCLUDES = [
    "bain capital",
    "putnam investments",
    "clarion partners",
    "huron valley",
]

# Sponsor companies: their jobs ALSO post to the consulting channel.
# Add names as they appear in the feeds (case-insensitive, whole-word match).
SPONSORS: list[str] = []

# ---------------------------------------------------------------------------
# Major areas: jobs in these categories only post if at least one location is
# in a major area below (or remote), OR the company is in good_companies.py.
# Other categories keep every US location.
# ---------------------------------------------------------------------------
MAJOR_AREA_CATEGORIES = [TECH, BUSINESS]
MAJOR_AREA_STATES = {"CA", "NY", "WA", "TX", "MA", "DC"}   # the whole state counts
MAJOR_AREA_CITIES = {
    # Chicago area
    "chicago", "evanston", "oak brook", "schaumburg", "naperville", "deerfield",
    # NYC side of New Jersey
    "jersey city", "hoboken", "newark", "weehawken",
    # NYC side of New Jersey (more)
    "harrison",
    # Atlanta, Denver / Boulder
    "atlanta", "denver", "boulder",
    # DC metro (Virginia / Maryland side)
    "arlington", "mclean", "reston", "tysons", "tysons corner", "alexandria",
    "herndon", "chantilly", "falls church", "bethesda", "rockville",
}
MAJOR_AREA_ALLOW_REMOTE = True

# Slack only gets well-known companies (good_companies.py, consulting firms,
# sponsors) in these channels. The other jobs in these categories still go to
# the Google Sheet, which keeps the full list.
SLACK_GOOD_COMPANIES_ONLY = [TECH, BUSINESS]

# Low-quality listings, dropped in every channel.
LOW_QUALITY_TITLE_PATTERNS = [
    r"\bunpaid\b", r"\(volunteer\)", r"\bvolunteer (intern|internship|position|role)s?\b",
    r"\bcommission(ed)?[- ](only|based)\b",
    r"\b100% commission\b", r"\bdoor[- ]to[- ]door\b", r"\bwork[- ]study\b",
    r"\bFWS\b", r"\bstudent worker\b", r"\bstudent assistant\b",
]
# Staffing agencies and train-then-place programs (matched like good companies).
LOW_QUALITY_COMPANIES = [
    "robert half", "insight global", "teksystems", "aerotek", "actalent",
    "allegis", "randstad", "adecco", "kforce", "kelly services", "manpower",
    "manpowergroup", "experis", "apex systems", "beacon hill staffing", "creative circle",
    "vaco", "jobot", "hays specialist recruitment", "hays recruitment", "michael page", "collabera", "revature",
    "synergisticit", "mthree", "talent path", "smoothstack", "fdm group",
    "cybercoders", "motion recruitment", "lucas group",
]

# ---------------------------------------------------------------------------
# Limits and state
# ---------------------------------------------------------------------------
MAX_AGE_DAYS = 14              # skip jobs posted longer ago than this
SEEN_PRUNE_DAYS = 90           # forget seen keys older than this
SEEN_REFRESH_DAYS = 45         # keys of jobs still listed are renewed after this
MAX_POSTS_PER_CHANNEL = 25     # per run; overflow posts next run
POST_DELAY_SECONDS = 1.1       # pause between Slack posts
HTTP_TIMEOUT_SECONDS = 60
SEEN_FILE = "seen.json"
