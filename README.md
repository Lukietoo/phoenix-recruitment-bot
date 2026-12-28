# Phoenix Opportunities Bot

Posts new US internship listings into Phoenix Consulting Group's Slack, one
message per job, sorted into 5 channels. Runs every 30 minutes on GitHub
Actions. It never posts the same job twice.

| Category | Channel |
|---|---|
| Programs (fellowships, rotational, early career…) | `#intern-programs` |
| CS / Engineering / Tech | `#intern-cs-engineering-tech` |
| Business / Finance / Banking | `#intern-business-finance-banking` |
| Consulting | `#intern-consulting` |
| Healthcare / Medicine | `#intern-humanities-healthcare-medicine` |

Channel names live in `config.py` (`PROFILES["intern"]["channels"]`). To rename a
channel, change it there.

## How it works

1. **Fetch** listings from six public GitHub feeds, in this priority order
   (when a job is in several, the earliest source's copy is posted):
   - [SimplifyJobs Summer2027-Internships](https://github.com/SimplifyJobs/Summer2027-Internships)
     (`listings.json`, active + visible only)
   - Jobright (what intern-list.com uses): the job table in 17
     `jobright-ai/2026-*-Internship` READMEs (SWE, data, business analyst,
     consultant, PM, marketing, design, public sector, accounting, management,
     sales, HR, support, legal, education, art, engineering). These only list
     the last 7 days.
   - [notify-careers/summer-2027-business-finance-internships-us](https://github.com/notify-careers/summer-2027-business-finance-internships-us):
     finance, accounting and consulting; refreshed weekly.
   - [SpeedyApply](https://github.com/speedyapply) 2027-SWE-College-Jobs and
     2027-AI-College-Jobs: US tech internships.
   - [DereC4/internships-and-newgrad](https://github.com/DereC4/internships-and-newgrad):
     mostly tech; many rows duplicate Simplify.
   - [cjxsez/underclassmen-opportunities](https://github.com/cjxsez/underclassmen-opportunities):
     freshman/sophomore internships and programs (scholarship sections skipped).
   If a source fails, the bot logs it and continues with the others.
   **Adding a source:** write an adapter in `sources/`, register it in
   `sources/__init__.py` and `config.py`. The first time the bot reads it, it
   records the source's current jobs without posting, so there's no flood.
   Each Jobright and SpeedyApply repo counts separately, even if its
   successful read returns no unique jobs. Adding a repo to
   `JOBRIGHT_INTERN_REPOS` is safe too. On the first real run, any failed
   feed prevents initialization until all configured feeds can be read.
2. **Filter** (`filters.py`): US only (any US location counts), no
   advanced-degree-only roles (PhD, MBA, master's, law school), no full-time
   jobs, nothing posted more than 14 days ago.
   Low-quality listings are dropped everywhere: unpaid/volunteer roles,
   commission-only or door-to-door sales, work-study jobs, and staffing
   agencies (`LOW_QUALITY_*` in `config.py`).
   **Tech and business** jobs must also be in a major area (California, New
   York, Washington, Texas, Massachusetts, DC, Chicago area, NYC side of New
   Jersey, DC suburbs, Atlanta, Denver/Boulder, or remote) **or** at a
   well-known company from `good_companies.py`. Edit `MAJOR_AREA_*` in
   `config.py` and the list in `good_companies.py` to change this.
3. **Classify** (`classify.py`): first matching rule wins:
   consulting firm → healthcare company (every role, unless consulting) →
   programs → health-titled roles → consulting → business → tech → source hint
   → programs. Legal, education, arts and policy roles that match nothing else
   are dropped. Keyword lists are at the top of the file; the healthcare
   company list (Abbott, Amgen, Gilead, Pfizer…) is in `good_companies.py`, and
   any company whose name says Health/Medical/Hospital/Pharma/Therapeutics
   counts too.
4. **Dedup** (`state.py`, `seen.json`): a job's key is
   `company | title | city`, normalized so the same job from both feeds posts once
   (the Simplify copy wins because it has real dates). Filtered-out jobs are
   recorded too. Keys older than 90 days are pruned.
5. **Post** (`slack_post.py`): oldest first, at most 25 per channel per run (the
   rest post next run), 1.1 s between posts, one retry on rate limits. A job
   is only marked seen after its post succeeds.

The **first run** (empty `seen.json`) records everything currently in the feeds
and posts nothing, so the channels don't get flooded.

## Setup

### 1. Create the Slack app (workspace admin)

1. Go to <https://api.slack.com/apps> → **Create New App** → **From scratch**.
   Name it (e.g. "Phoenix Opportunities") and pick the Phoenix workspace.
2. In the sidebar, open **OAuth & Permissions**. Under **Scopes → Bot Token
   Scopes**, add:
   - `chat:write`: post messages
   - `chat:write.public`: post to public channels without being invited
3. At the top of the same page, click **Install to Workspace** → **Allow**.
4. Copy the **Bot User OAuth Token** (starts with `xoxb-`). Treat it like a
   password.
5. Optional: under **Basic Information → Display Information**, set an icon and
   description.
6. Create the 5 channels (public). If you make any of them private, invite the
   bot to it with `/invite @Phoenix Opportunities`.

### 2. Add the token to GitHub

Repo → **Settings → Secrets and variables → Actions → New repository secret**:
name `SLACK_BOT_TOKEN`, value the `xoxb-` token.

### 3. Turn it on

The workflow (`.github/workflows/post-jobs.yml`) runs every 30 minutes (at :07
and :37 past the hour) and can
also be started by hand from the **Actions** tab (**Post new internships → Run
workflow**, with an optional dry-run checkbox). After each run it commits the
updated `seen.json`.

The first scheduled run seeds `seen.json` and posts nothing. New jobs start
appearing from the second run on.

> GitHub disables scheduled workflows after 60 days without repo activity. The
> bot commits `seen.json` almost every run, which counts as activity.

### 4. Optional: Google Sheet log

The Google Sheet is the full list: every job that passes the filters, newest
at the top. Slack is the highlights: in the tech and business channels, only
well-known companies (`good_companies.py`, consulting firms, sponsors) are
posted; smaller companies there go to the sheet only. Consulting, healthcare
and programs post everything to Slack. (`SLACK_GOOD_COMPANIES_ONLY` in
`config.py`.)
Members get comment access only; the bot is the only thing that writes rows.

**Tabs:** All Jobs, one per channel (Consulting, Business & Finance, CS &
Tech, Healthcare, Programs), and Underclassmen. **Columns:** Company, Role,
Application Link, Location, Channel, Date Posted, Date Added, Term (plus two
hidden columns the script uses: Key, to skip duplicates, and Underclassmen).

1. In the Google account that should own it (ideally a club account), create
   a blank Google Sheet, e.g. "Phoenix Internship Tracker".
2. **Extensions → Apps Script.** Delete the sample code, paste in all of
   [`apps_script/Code.gs`](apps_script/Code.gs), and save.
3. In the toolbar's function menu pick **setup**, click **Run**, and allow the
   permissions it asks for (Google warns that the app isn't verified because
   it's your own script: **Advanced → Go to … → Allow**). When it finishes,
   open the **Execution log** and copy the bot token it printed.
4. **Deploy → New deployment →** gear icon **→ Web app.** Execute as **Me**;
   Who has access **Anyone** (the bot can't sign in to Google; the token is
   what protects it). **Deploy** and copy the **Web app URL**.
5. In the GitHub repo, **Settings → Secrets and variables → Actions**, add
   `SHEETS_WEBHOOK_URL` (the URL) and `SHEETS_WEBHOOK_TOKEN` (the token).
6. **Share** the sheet with members as **Commenter** (or set General access to
   "Anyone with the link: Commenter").

**Updating a sheet made with the earlier version** (the one with Tags, Slack
Post and a Consulting Tracker tab): paste the new `Code.gs` over the old one
and save, then **Deploy → Manage deployments →** pencil icon **→ Version: New
version → Deploy** (the URL stays the same). Then pick **migrateLayout** in
the function menu and **Run** it once. It moves existing rows into the new
column order and removes the Consulting Tracker tab; running it again is
harmless. Don't run `setup` again.

The sheet fills with jobs posted from then on. If the sheet can't be reached,
the run still posts to Slack and the rows wait in `sheet_queue.json` for the
next run. After editing `Code.gs`, use **Deploy → Manage deployments → Edit →
New version** so the URL stays the same.

### 5. Recommended: an outside timer

GitHub starts scheduled runs late or skips them (in the first week it ran 19
of ~380). A free timer at [cron-job.org](https://cron-job.org) can start the
workflow every 30 minutes instead; GitHub's own schedule stays as a backup,
and the workflow never runs twice at once.

1. **GitHub token:** your avatar → **Settings → Developer settings →
   Personal access tokens → Fine-grained tokens → Generate new token.**
   Repository access: **Only select repositories →** this repo. Repository
   permissions: **Actions → Read and write.** Nothing else. Copy the token.
2. **cron-job.org:** sign up, then **Create cronjob**:
   - URL: `https://api.github.com/repos/Lukietoo/phoenix-recruitment-bot/actions/workflows/post-jobs.yml/dispatches`
   - Schedule: every 30 minutes (custom: minutes `7,37`, every hour)
   - Advanced → Request method: **POST**
   - Headers:
     - `Accept: application/vnd.github+json`
     - `Authorization: Bearer <your token>`
     - `X-GitHub-Api-Version: 2022-11-28`
     - `Content-Type: application/json`
   - Request body: `{"ref":"main"}`
3. Save and use **Test run**: a working setup answers **HTTP 204**, and a new
   "Manually run" entry appears in the repo's Actions tab.

When the token expires, generate a new one and paste it into the cronjob.

## Running locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then paste your xoxb- token into .env
```

| Command | What it does |
|---|---|
| `DRY_RUN=1 python bot.py` | Prints what would post to each channel, with counts. Posts nothing and doesn't touch `seen.json`. |
| `TEST_CHANNEL=bot-test python bot.py` | Sends posts to `#bot-test` instead of the real channels (max 5, change with `MAX_POSTS=`). Skips first-run seeding and never writes `seen.json`, so the real channels still get these jobs. |
| `python bot.py` | A real run, same as GitHub Actions. |
| `python report.py` | Live volume report: 10 samples per channel, average jobs/day per channel, and consulting titles that landed elsewhere. |
| `python -m pytest -q` | Runs the tests (no network). |

## Configuration (`config.py`)

- `PROFILES`: channels and sources per job type. Full-time later = add a
  `"fulltime"` profile with its own sources and channels, then add it to
  `ACTIVE_PROFILES`.
- `CONSULTING_FIRMS`: firms whose jobs go to `#intern-consulting` (unless the
  title is clearly tech, e.g. "Software Engineer"). `CONSULTING_FIRM_EXCLUDES`
  blocks look-alikes such as Bain Capital.
- `SPONSORS`: club sponsors. Their jobs also post to `#intern-consulting`.
- `MAX_AGE_DAYS`, `MAX_POSTS_PER_CHANNEL`, `SEEN_PRUNE_DAYS`, `POST_DELAY_SECONDS`.

To change sorting, edit `KEYWORDS` / `EXCLUDE_PHRASES` in `classify.py` and add a
case to `tests/test_classify.py`.

## Resetting

- **Re-post a job:** delete its lines from `seen.json` and commit.
- **Start over without flooding:** set `seen.json` to `{}`. The next run seeds again.

## Files

```
bot.py              entry point: fetch → filter → classify → dedup → post
sources/            one adapter per feed, all returning the Job dataclass
  simplify.py
  jobright.py
  notify.py
  speedyapply.py
  derec.py
  underclassmen.py
  markdown.py       shared markdown-table helpers
filters.py          US / degree / age filters
classify.py         category rules and keyword lists
slack_post.py       Block Kit message + posting with rate limiting
state.py            seen.json + dedup keys
sheets.py           Google Sheet rows (sent to apps_script/Code.gs)
apps_script/        the Apps Script to paste into the Google Sheet
config.py           channels, sources, firm lists, areas, limits
good_companies.py   well-known employers (tech/business location exception)
report.py           live volume report (dev tool)
seen.json           state, committed by the workflow
tests/              pytest (fixtures/ has a saved Jobright README)
```
