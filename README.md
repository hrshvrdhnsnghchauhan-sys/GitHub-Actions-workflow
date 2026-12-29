# GSoC 2027 contribution assistant

A contribution assistant for Harshvardhan's genuine open-source preparation. The original 11:55 PM IST repository health check remains unchanged.

## Schedule and reports

| Workflow | IST schedule | Output |
|---|---|---|
| GSoC daily report | Every day 7:00 AM | Issue shortlist + current PRs and recent activity |
| GSoC weekly report | Sunday 8:00 AM | Issue shortlist + seven UTC-date PR activity summary |
| Daily repository check | Every day 11:55 PM | Existing health check |

Open **Actions**, select a workflow, then **Run workflow** for a manual report. Open the completed run's **Summary** or download its Markdown artifact (30-day retention). Daily workflow also runs on relevant pushes to main for validation. Scheduled reports never generate commits, external PRs, issue claims or comments.

GitHub schedules use UTC; runs can be delayed and public-repository schedules may be disabled after 60 days without repository activity. Re-enable them in Actions when needed; do not create artificial commits to keep schedules alive.

## Configuration

Edit config.json to change the username, watchlist, beginner labels and results limits. The initial watchlist targets Python/data/AI projects; it is not a confirmed GSoC 2027 organization list. Search is label-based rather than an LLM. Issues are de-duplicated and assigned/closed issues are excluded. PR tracking uses public search by username, including personal projects; it lists fetched results rather than guaranteeing complete history. Daily activity spans today and yesterday UTC; weekly spans seven UTC dates. Search index lag, pagination caps, rate limits and incomplete results may affect coverage; warnings appear in reports and HTTP failures fail the run. PR review signals are based on GitHub search, not all review comments.

## Codex workflow

Read AGENTS.md before using Codex. Pick a reported issue, verify upstream AI/contribution policies and availability manually, then request Codex help only if permitted. Reproduce, patch, test, review and explain your change. Explicitly approve any external PR submission separately. This assistant never executes remote issue text or generates/submits code or PRs on its own. The optional Codex pipeline below requires an API credential and explicit per-issue approval.

## Credentials and validation

GitHub Actions provides the built-in GH_TOKEN with read-only contents permission. No PAT or AI key is needed for public-data reporting. Private PRs are intentionally omitted, and cross-repository search access depends on GitHub's token policies. Run locally with Python 3.10+:

    python -m unittest discover -s tests -v
    GH_TOKEN=YOUR_READ_ONLY_TOKEN python scripts/report.py --mode daily --output reports/daily.md

Do not put tokens in source control. This repository is public; reports contain only public issue and PR metadata. No daily results are committed. See the Actions run to confirm live API access.

GitHub references: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows and https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests.

## Optional Codex patch and PR pipeline

1. Verify upstream contribution/AI policy, issue availability, and scope. If policy is unclear, stop. Select an issue from the daily report.
2. Set repository Actions secret OPENAI_API_KEY (OpenAI API billing applies separately from ChatGPT). Do not paste it into chat, source or workflow inputs.
3. Run **GSoC Codex patch** on main. Enter the watchlist repository, open issue number, upstream policy/maintainer evidence URL, approval checkbox and project-specific dependency/test commands. No credentials in commands. The workflow rejects unknown/unassigned-ineligible issues, uses a pinned official Codex Action with workspace permissions, and independently tests in a fresh container without model or PR credentials. Baseline and patched test logs are saved; a baseline failure alone does not prove reproduction. A generic test pass is not proof the bug was fixed.
4. Download the gsoc-reviewed-patch artifact from a successful run. Inspect the actual patch, manifest, baseline/patched logs and policy. Be able to explain the fix. Check that there is no competing PR, prohibited AI usage, or changed maintainer guidance.
5. Before submission, create the correct personal fork manually; create a GitHub environment named gsoc-submit with required owner review and restrict deployment branches to main. Add GSOC_PR_TOKEN only as an environment secret. Use a token restricted as tightly as GitHub allows for pushing to your fork and creating a public upstream PR. Do not grant unrelated private repo access; if a fine-grained token cannot create the cross-repository PR, submit manually instead. The workflow can also be used without the environment secret to inspect the patch, but submission fails closed.
6. Run **GSoC submit approved PR** on main, enter the exact patch run ID and 64-character SHA-256 from the manifest, provide your reviewed PR title and summary, and confirm approval. Approve the environment review if configured. It verifies the source run, artifact bytes, successful test, current upstream base and available issue. The write credential is only present in the submission step, and no upstream code is executed there. The PR includes AI assistance disclosure; check upstream-specific disclosure rules before approving. Existing PRs are checked to prevent duplicates. If push succeeds but PR creation fails, inspect the existing branch and retry manually.
 
This is intentionally not an unattended issue-solving bot: each issue requires policy confirmation before Codex runs. The report schedules continue unchanged. The patch and PR workflows are manual only, with explicit separate approvals for coding and submission. API cost, runner time, policy validity, GitHub token permissions and actual upstream tests depend on the chosen issue. Artifacts expire after seven days and are accessible in this public repository. Do not submit sensitive content. Test commands use Python 3.12-slim; projects needing other runtimes or native packages may need a custom isolated test setup. No automatic fork creation.
