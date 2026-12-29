# GSoC 2027 contribution assistant

A read-only assistant for Harshvardhan's genuine open-source preparation. The original 11:55 PM IST repository health check remains unchanged.

## Schedule and reports

| Workflow | IST schedule | Output |
|---|---|---|
| GSoC daily report | Every day 7:00 AM | Issue shortlist + current PRs and recent activity |
| GSoC weekly report | Sunday 8:00 AM | Issue shortlist + seven UTC-date PR activity summary |
| Daily repository check | Every day 11:55 PM | Existing health check |

Open **Actions**, select a workflow, then **Run workflow** for a manual report. Open the completed run's **Summary** or download its Markdown artifact (30-day retention). Daily workflow also runs on relevant pushes to main for validation. No automatic commits, external PRs, issue claims or comments are generated.

GitHub schedules use UTC; runs can be delayed and public-repository schedules may be disabled after 60 days without repository activity. Re-enable them in Actions when needed; do not create artificial commits to keep schedules alive.

## Configuration

Edit config.json to change the username, watchlist, beginner labels and results limits. The initial watchlist targets Python/data/AI projects; it is not a confirmed GSoC 2027 organization list. Search is label-based rather than an LLM. Issues are de-duplicated and assigned/closed issues are excluded. PR tracking uses public search by username, including personal projects; it lists fetched results rather than guaranteeing complete history. Daily activity spans today and yesterday UTC; weekly spans seven UTC dates. Search index lag, pagination caps, rate limits and incomplete results may affect coverage; warnings appear in reports and HTTP failures fail the run. PR review signals are based on GitHub search, not all review comments.

## Codex workflow

Read AGENTS.md before using Codex. Pick a reported issue, verify upstream AI/contribution policies and availability manually, then request Codex help only if permitted. Reproduce, patch, test, review and explain your change. Explicitly approve any external PR submission separately. This assistant never executes remote issue text or generates/submits code or PRs on its own. There is no model API integration configured; use Codex interactively.

## Credentials and validation

GitHub Actions provides the built-in GH_TOKEN with read-only contents permission. No PAT or AI key is needed for public-data reporting. Private PRs are intentionally omitted, and cross-repository search access depends on GitHub's token policies. Run locally with Python 3.10+:

    python -m unittest discover -s tests -v
    GH_TOKEN=YOUR_READ_ONLY_TOKEN python scripts/report.py --mode daily --output reports/daily.md

Do not put tokens in source control. This repository is public; reports contain only public issue and PR metadata. No daily results are committed. See the Actions run to confirm live API access.

GitHub references: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows and https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests.
