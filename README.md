# GSoC 2027 contribution assistant

A contribution assistant for Harshvardhan's genuine open-source preparation. The original 11:55 PM IST repository health check remains unchanged.


## Start and finish email alerts

1. In [Actions secrets](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/settings/secrets/actions), set three private repository secrets. Use a provider that supports authenticated SMTP. A dedicated sending mailbox with an app-specific password is preferable. Never send credentials in chat, commit them or paste them in a workflow form.
   - `GSOC_SMTP_HOST` is the provider's SMTP hostname without a scheme.
   - `GSOC_SMTP_USER` is your full email address. Mail goes only to that same address.
   - `GSOC_SMTP_PASSWORD` is the provider's SMTP credential. Port 465 uses implicit TLS. For STARTTLS, set repository **variable** `GSOC_SMTP_PORT` to `587`.
2. Open [GSoC email alerts](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/actions/workflows/gsoc-alerts.yml) and run on main for one test message. Check your inbox and spam. Without credentials, automatic alerts warn and skip. The manual test fails if unconfigured. SMTP acceptance does not guarantee delivery.
3. For the separate ChatGPT cloud run, [create the prefilled status issue](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/issues/new?title=GSoC%20Cloud%20Coding%20status&body=GSoC%20status%20v1%20%7C%20ready) as owner, exactly once. This explicitly opts into **public** status and timestamp edits to this issue only. Leave the title `GSoC Cloud Coding status` and body `GSoC status v1 | ready` unchanged when opening it. The task replaces the body with `GSoC status v1 | started | YYYY-MM-DD HH:MM:SS IST` then `finished` or `blocked` in the same format. Close the issue to opt out. No issue is required for ordinary Actions alerts.

The separate notification job listens to start and completion events for six named main-branch workflows, including failure and cancellation. It uses trusted controller code, never downloads artifacts or executes event payloads. Events are asynchronous and messages can arrive late or out of order. A cloud session that cannot start, lacks GitHub write access, or is interrupted may miss a signal. A finished signal can mean no eligible work. See the run summary or chat for actual results.

## Pandas review and triage alerts

[Pandas alerts](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/actions/workflows/pandas-watch.yml) checks every 15 minutes on GitHub Actions. Use **Run workflow** on main for an extra check or **Disable workflow** to pause. It sends one digest to the existing SMTP mailbox only when pandas issue #73431 loses `Needs Triage` or someone else submits a review, inline reply or discussion comment on PR #73372 or #73426. It excludes bots and the owner's own posts. Mail contains event types, reviewer names, IST times and GitHub links. No comment bodies are included.

The job reads GitHub with a read-only token. It uses the previous successful run as its checkpoint, with a two-minute delay for GitHub indexing. Failed checks or SMTP attempts are retried at the next run. GitHub scheduling delays can increase latency. Retain successful run history to avoid replaying alerts. A job interrupted after SMTP acceptance can also repeat a message. The initial push sends one marked test message. For a repeat test, select the test email option in **Run workflow**. The subject includes the run ID. SMTP acceptance confirms submission to the mail server, but inbox placement requires checking the mailbox.

## CI and review follow-up

Reports include GitHub search results for failing and pending CI. The scheduled cloud session checks live PR heads, failing jobs and review threads. It compares failures to the base and prepares a tested fix only for a relevant, actively approved queue entry. Review feedback is checked daily. This is not an instant CI webhook. For pandas, personally handle claims, pushes, PRs, disclosures and all community wording. No automatic operation below can target pandas.

## GSoC approved action (no paid API)

The optional [owner workflow](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/actions/workflows/gsoc-owner.yml) performs one operation per explicit approval. Keep using chat and manual posting if the project prohibits automation or the token cannot be narrowly scoped. This job does not need an OpenAI key. It is independent of the older paid pipeline.

- First confirm explicit permission for AI and the intended action, issue availability, competing PRs and scope. Use only projects on the watchlist. Create your own public fork before push. Push and PR also require a matching active owner-approved queue entry on main, with the exact policy URL, issue, safe setup and meaningful test commands.
- Configure [environment gsoc-submit](https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow/settings/environments) with a main-only deployment rule and owner review. Set `GSOC_PR_TOKEN` only as an environment secret with the minimum access for the intended action. A fork push needs contents write to the fork. Posting to upstream may require separate permissions your token cannot grant. Do not broaden access to unrelated repositories. Use manual submission if unavailable.
- Choose **Run workflow** on main, select the operation and enter repository, number, upstream policy URL and exact public JSON details below. Review before ticking approval. The workflow cannot validate the meaning of the policy URL. Never put secrets in inputs. Every run is a fresh approval. A push never submits a PR.

| Operation | Number | Reviewed details JSON |
|---|---|---|
| claim | Issue | `{"body":"exact project-approved claim text"}` sends one request. Verify actual assignment afterwards. |
| push | Issue | `{"base":"40 hex","title":"commit title","sha256":"64 hex","patch_b64":"base64 of reviewed patch"}`. Include `"pr":123` only for a repair based on the exact head of your current PR. |
| pr | Issue | `{"base":"upstream SHA","head":"pushed SHA","title":"title","body":"your explanation, tests and accurate AI disclosure"}` |
| reply | PR | `{"head":"current PR SHA","comment_id":123,"body":"your exact reply"}`. For a conversation comment add `"conversation":true`. Otherwise use a root inline review comment ID. |

For a small reviewed patch, generate push details locally with this command. Substitute the actual patch file, base SHA and title. Compare the digest with the review report before submitting. Large patches that exceed the workflow input limit must be handled manually.

```sh
python3 - change.patch BASE_SHA "Commit title" <<'PY'
import base64, hashlib, json, pathlib, sys
data = pathlib.Path(sys.argv[1]).read_bytes()
print(json.dumps(dict(base=sys.argv[2], title=sys.argv[3],
                      sha256=hashlib.sha256(data).hexdigest(),
                      patch_b64=base64.b64encode(data).decode())))
PY
```

A push preflight applies the exact patch and runs the configured baseline and patched tests in separate Python 3.12 containers without credentials. The write job runs on a fresh runner and checks the patch and target again. It pushes only to your fork's `gsoc-issue-N` branch without force. For a new PR, use the first tested push on a current upstream base. For subsequent commits to an existing PR, include its number and latest head. If setup or tests fail, review locally. No retries, empty commits, new forks or merges are performed automatically.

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

## Codex workflow — no-extra-cost default

Read AGENTS.md before using Codex. Pick a reported issue, verify upstream AI/contribution policies and availability manually, then request Codex help only if permitted. Reproduce, patch, test, review and explain your change. Explicitly approve any external PR submission separately. This assistant never executes remote issue text or generates/submits code or PRs on its own. The optional Codex pipeline below requires an API credential and explicit per-issue approval.

## Credentials and validation

GitHub Actions provides the built-in GH_TOKEN with read-only contents permission. No PAT or AI key is needed for public-data reporting. Private PRs are intentionally omitted, and cross-repository search access depends on GitHub's token policies. Run locally with Python 3.10+:

    python -m unittest discover -s tests -v
    GH_TOKEN=YOUR_READ_ONLY_TOKEN python scripts/report.py --mode daily --output reports/daily.md

Do not put tokens in source control. This repository is public; reports contain only public issue and PR metadata. No daily results are committed. See the Actions run to confirm live API access.

GitHub references: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows and https://docs.github.com/en/search-github/searching-on-github/searching-issues-and-pull-requests.

## Optional paid API Codex patch and PR pipeline (disabled by default)

Do not use this section for no-extra-cost operation. Both cloud coding/submission jobs are gated by repository variable GSOC_ENABLE_PAID_API=true, which must only be set if you explicitly choose paid API usage.

1. Verify upstream contribution/AI policy, issue availability, and scope. If policy is unclear, stop. Select an issue from the daily report.
2. Set repository Actions secret OPENAI_API_KEY (OpenAI API billing applies separately from ChatGPT). Do not paste it into chat, source or workflow inputs.
3. Run **GSoC Codex patch** on main. Enter the watchlist repository, open issue number, upstream policy/maintainer evidence URL, approval checkbox and project-specific dependency/test commands. No credentials in commands. The workflow rejects unknown/unassigned-ineligible issues, uses a pinned official Codex Action with workspace permissions, and independently tests in a fresh container without model or PR credentials. Baseline and patched test logs are saved; a baseline failure alone does not prove reproduction. A generic test pass is not proof the bug was fixed.
4. Download the gsoc-reviewed-patch artifact from a successful run. Inspect the actual patch, manifest, baseline/patched logs and policy. Be able to explain the fix. Check that there is no competing PR, prohibited AI usage, or changed maintainer guidance.
5. Before submission, create the correct personal fork manually; create a GitHub environment named gsoc-submit with required owner review and restrict deployment branches to main. Add GSOC_PR_TOKEN only as an environment secret. Use a token restricted as tightly as GitHub allows for pushing to your fork and creating a public upstream PR. Do not grant unrelated private repo access; if a fine-grained token cannot create the cross-repository PR, submit manually instead. The workflow can also be used without the environment secret to inspect the patch, but submission fails closed.
6. Run **GSoC submit approved PR** on main, enter the exact patch run ID and 64-character SHA-256 from the manifest, provide your reviewed PR title and summary, and confirm approval. Approve the environment review if configured. It verifies the source run, artifact bytes, successful test, current upstream base and available issue. The write credential is only present in the submission step, and no upstream code is executed there. The PR includes AI assistance disclosure; check upstream-specific disclosure rules before approving. Existing PRs are checked to prevent duplicates. If push succeeds but PR creation fails, inspect the existing branch and retry manually.
 
This is intentionally not an unattended issue-solving bot: each issue requires policy confirmation before Codex runs. The report schedules continue unchanged. The patch and PR workflows are manual only, with explicit separate approvals for coding and submission. API cost, runner time, policy validity, GitHub token permissions and actual upstream tests depend on the chosen issue. Artifacts expire after seven days and are accessible in this public repository. Do not submit sensitive content. Test commands use Python 3.12-slim; projects needing other runtimes or native packages may need a custom isolated test setup. No automatic fork creation.


## No-extra-cost local workflow (recommended)

Use your existing ChatGPT subscription and GitHub CLI browser login. No API key, manual PAT, billing setup or credential sharing is needed. ChatGPT usage limits still apply. Scheduled cloud reports continue at 7 AM IST / Sunday 8 AM. The local code-fixing stage requires your computer to be awake and online; this is not an unattended cloud coding bot.

### One-time Mac setup

Install/update Codex, GitHub CLI and a working Docker Engine (Docker Desktop for eligible personal use, or a compatible free local engine). If Homebrew and npm are already installed:

    brew install gh
    npm install -g @openai/codex
    codex login
    gh auth login --hostname github.com --git-protocol https --web

Sign in with ChatGPT, not API key. Use GitHub account hrshvrdhnsnghchauhan-sys. Verify Docker is running with docker info. If you already use the controller repository locally, pull main; otherwise clone it:

    git clone https://github.com/hrshvrdhnsnghchauhan-sys/GitHub-Actions-workflow.git
    cd GitHub-Actions-workflow

### Prepare and test one approved issue

    python3 -m scripts.free_codex prepare

Choose a watchlist issue from the daily report and manually verify upstream contribution/AI rules, availability and scope. Enter the policy evidence URL, safe public dependency setup command and targeted test command. Type APPROVE ISSUE only once you have verified them. Codex uses workspace-write sandbox, forces ChatGPT login and does not inherit API or GitHub tokens. Tests run independently in disposable Python 3.12 containers without mounted credentials, with public dependency network access. Generated patch, logs, hash and manifest live in ignored free-runs/ folders. Test failure stops submission. Some projects require a different test image or native dependencies; adapt deliberately, not by bypassing isolation.

### Submit after exact review

Read and understand the patch and both test logs. Create the correct personal fork manually. Recheck policy and competing PRs. Then use the run ID and exact SHA-256 printed by prepare:

    python3 -m scripts.free_codex submit --run RUN_ID --sha PATCH_SHA256

Enter a meaningful PR title and explanation, and type SUBMIT only when you approve the exact patch. Script rechecks upstream base, issue, fork, patch hash and tests before pushing to your fork and opening a PR via your existing GitHub CLI browser authorization. It will not submit automatically on an unreviewed issue. Local manifests are not cryptographic attestations of tests; do not edit them. Use manual submission if GitHub permissions or upstream policy require it.

No API credentials or Codex login files are ever placed in Actions secrets. Use the paid workflow only if you later specifically choose to enable it.


## Laptop-off cloud coding queue (no paid API)

The scheduled ChatGPT cloud task can read this repository through its connected GitHub account. It uses current ChatGPT plan allowances, not a paid API key. Task availability, execution environment, network/dependency access and usage limits apply.

Review the daily issue report. Confirm upstream AI/contribution policy, issue availability and scope. Ask ChatGPT to add the specifically approved issue to cloud-queue.json, or edit it yourself. Each approved_issues entry should have:
- repository: a repository in config.json
- issue_number: positive integer
- policy_url: an upstream policy or maintainer permission link
- approved_by: hrshvrdhnsnghchauhan-sys
- approved: true
- setup_command and test_command: project-specific public dependency and test commands, no secrets
- scope: concise human-approved task description

Only explicitly approved entries can be coded; queued items are never permission to post, fork, commit, push or open a PR. The scheduled task rechecks availability and policy, prepares a patch and tests when a cloud coding environment is available, and reports limitations truthfully. Review the actual patch and test results before authorizing any external submission separately. Remove a completed or revoked entry when no further work is desired. No artificial or scheduled commits are generated. The local workflow remains available as a fallback; paid API remains opt-in only.
