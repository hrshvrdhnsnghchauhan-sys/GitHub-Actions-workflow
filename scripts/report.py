"""Read-only, dependency-free GitHub issue and PR reporting."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9-]+$")
URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/(?:issues|pull)/[0-9]+$")


def validate(config):
    if not LOGIN_RE.fullmatch(config["github_user"]):
        raise ValueError("Invalid GitHub user")
    if not 1 <= config["search_pages"] <= 3 or not 1 <= config["max_per_repository"] <= 20:
        raise ValueError("Invalid search limits")
    repos = [entry["repo"] for entry in config["repositories"]]
    if not repos or len(repos) != len(set(repos)) or not all(REPO_RE.fullmatch(r) for r in repos):
        raise ValueError("Invalid or duplicate repositories")
    if not config["labels"] or not all(re.fullmatch(r"[A-Za-z0-9 _-]+", s) for s in config["labels"]):
        raise ValueError("Invalid issue labels")
    return config


def md(value):
    # Render remote text as plain text, never raw HTML, mentions, or Markdown links.
    value = " ".join(str(value).split())
    return "".join("&#" + str(ord(c)) + ";" if c in "\\\x60*_[]<>|&@#!~()" else c for c in value)


def link(item):
    url = item.get("html_url", "")
    title = md(item.get("title", "Untitled"))
    return f"[{title}]({url})" if URL_RE.fullmatch(url) else title


class Search:
    def __init__(self, token, pages):
        self.token = token
        self.pages = pages
        self.warnings = []
        self.failed = False
        self.last_request = None

    def get(self, query):
        result = []
        for page in range(1, self.pages + 1):
            params = urllib.parse.urlencode({"q": query, "sort": "updated", "order": "desc",
                                             "per_page": 50, "page": page})
            req = urllib.request.Request("https://api.github.com/search/issues?" + params,
                                         headers={"Accept": "application/vnd.github+json",
                                                  "Authorization": "Bearer " + self.token,
                                                  "X-GitHub-Api-Version": "2022-11-28",
                                                  "User-Agent": "gsoc-contribution-assistant"})
            if self.last_request is not None:
                time.sleep(max(0, 2.2 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=25) as response:
                    data = json.load(response)
            except (OSError, ValueError) as exc:
                self.failed = True
                self.warnings.append(f"Search failed: {query} ({type(exc).__name__}, HTTP {getattr(exc, 'code', 'n/a')})")
                break
            result.extend(data["items"])
            if data.get("incomplete_results"):
                self.warnings.append("GitHub returned incomplete results: " + query)
            if len(result) >= data["total_count"] or len(data["items"]) < 50:
                break
            if page == self.pages:
                self.warnings.append("Results capped by configured page limit: " + query)
        return result


def candidates(items, limit):
    unique = {}
    for item in items:
        url = item.get("html_url", "")
        if (not URL_RE.fullmatch(url) or "/issues/" not in url
                or item.get("state") != "open" or item.get("assignees") or item.get("pull_request")):
            continue
        unique[url] = item
    return sorted(unique.values(), key=lambda x: (
        "good first issue" in {l["name"].lower() for l in x.get("labels", [])},
        x.get("updated_at", "")), reverse=True)[:limit]


def discover(config, search):
    lines = ["## Python / AI-ML issue shortlist",
             "Unassigned, open, labeled candidates from the configured watchlist. "
             "No issue has been claimed; check linked PRs and maintainer availability.",
             "AI policy status: **unverified for every repository**. Read upstream rules before AI-assisted coding.", ""]
    for entry in config["repositories"]:
        repo = entry["repo"]
        lines += [f"### {repo} — {md(entry['focus'])}",
                  f"[Repository and contributing guidelines](https://github.com/{repo})"]
        matches = []
        for label in config["labels"]:
            matches += search.get(f'is:public is:issue is:open no:assignee repo:{repo} label:"{label}"')
        selected = candidates(matches, config["max_per_repository"])
        lines += [f"- {link(item)} · updated {md(item.get('updated_at', '')[:10])}" for item in selected]
        if not selected:
            lines.append("- No candidates returned (check warnings below).")
        lines.append("")
    return lines


def track(config, search, now, days):
    # GitHub search uses UTC civil dates, not an exact rolling-window timestamp.
    since = (now.astimezone(dt.timezone.utc).date() - dt.timedelta(days=days - 1)).isoformat()
    prefix = f"is:public is:pr author:{config['github_user']}"
    sections = [
        ("Open PRs", "is:open"),
        ("Open PRs with failing CI", "is:open status:failure"),
        ("Open PRs with pending CI", "is:open status:pending"),
        ("Open PRs with requested changes", "is:open review:changes_requested"),
        ("Open PRs with recent activity", f"is:open updated:>={since}"),
        ("PRs opened in period", f"created:>={since}"),
        ("Merged in period", f"is:merged merged:>={since}"),
        ("Closed without merge in period", f"is:closed is:unmerged closed:>={since}"),
    ]
    lines = ["## Public pull request tracking", f"Reporting window: UTC dates from {since} (inclusive). "
             "Open-PR and changes-requested sections are current snapshots. Search includes personal repositories; "
             "not all results are upstream contributions. Counts refer to fetched rows only.", ""]
    for name, qualifiers in sections:
        rows = search.get(prefix + " " + qualifiers)
        rows = list({item["html_url"]: item for item in rows
                     if URL_RE.fullmatch(item.get("html_url", "")) and "/pull/" in item["html_url"]}.values())
        lines.append(f"### {name} — {len(rows)} returned")
        lines += [f"- {link(item)} · updated {md(item.get('updated_at', '')[:10])}" for item in rows]
        if not rows:
            lines.append("- None returned (check warnings below).")
        lines.append("")
    return lines


def report(config, search, mode, now):
    days = 7 if mode == "weekly" else 2
    lines = [f"# GSoC 2027 {mode} report", f"Generated: {now.astimezone(IST):%Y-%m-%d %H:%M IST}",
             "Research only; 2027 organization participation and AI policies are not verified.", ""]
    lines += discover(config, search)
    lines += track(config, search, now, days)
    lines += ["## Your next steps", "1. Pick one issue and verify upstream contribution and AI rules.",
              "2. Reproduce it and check for existing fixes; discuss scope if required.",
              "3. Prepare a minimal patch and tests. Review and approve before any external submission.", ""]
    if search.warnings:
        lines += ["## Data quality warnings"] + ["- " + md(w) for w in search.warnings]
    else:
        lines += ["No API errors or page-limit warnings reported."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["daily", "weekly"], default="daily")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN")
    if not token:
        parser.error("GH_TOKEN required; GitHub Actions supplies its built-in token")
    config = validate(json.loads((ROOT / "config.json").read_text()))
    search = Search(token, config["search_pages"])
    markdown = report(config, search, args.mode, dt.datetime.now(dt.timezone.utc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(markdown)
    return int(search.failed)


if __name__ == "__main__":
    sys.exit(main())
