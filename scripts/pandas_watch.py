"""Email new pandas activity. No checkout of upstream code or upstream writes."""
from datetime import datetime, timedelta
import json
import os
import re
from urllib.request import Request, urlopen

from scripts import alerts
from scripts.codex_pipeline import CONTROLLER, OWNER

PANDAS = "pandas-dev/pandas"
WEB = "https://github.com/" + PANDAS
START = "2027-01-02T09:54:00Z"
PRS = (73372, 73426)


def get(path):
    req = Request("https://api.github.com/repos/" + path, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Accept": "application/vnd.github+json",
    })
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def pages(path):
    page = 1
    while True:
        rows = get(f"{PANDAS}/{path}?per_page=100&page={page}")
        if not isinstance(rows, list):
            raise ValueError("Unexpected GitHub response")
        yield from rows
        if len(rows) < 100:
            break
        page += 1


def cutoff(run):
    # Give the events API some time to catch up. Use immutable creation times
    # so that re-running an old job cannot move the cursor into the future.
    dt = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
    return (dt - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")


def window():
    run = get(f"{CONTROLLER}/actions/runs/{int(os.environ['GITHUB_RUN_ID'])}")
    history = get(f"{CONTROLLER}/actions/workflows/{run['workflow_id']}/runs"
                  "?branch=main&status=success&per_page=20")["workflow_runs"]
    since = max([START] + [cutoff(old) for old in history])
    return since, cutoff(run)


def human(item):
    user = item.get("user") or {}
    login = user.get("login") or ""
    if (user.get("type") == "User" and login.casefold() != OWNER.casefold()
            and re.fullmatch(r"[A-Za-z0-9-]+", login)):
        return login
    return None


def activity(start, end):
    for item in pages("issues/73431/events"):
        if (item["event"] == "unlabeled" and item["label"]["name"] == "Needs Triage"
                and start <= item["created_at"] < end):
            yield item["created_at"], "#73431 Needs Triage removed", f"{WEB}/issues/73431"

    for number in PRS:
        link = f"{WEB}/pull/{number}"
        reviews = set()
        for item in pages(f"pulls/{number}/reviews"):
            when = item.get("submitted_at")
            login = human(item)
            if not login or not when or not start <= when < end:
                continue
            state = item["state"].upper()
            if state not in ("COMMENTED", "APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
                continue
            rid = int(item["id"])
            reviews.add(rid)
            label = state.lower().replace("_", " ")
            yield when, f"#{number} @{login} review ({label})", f"{link}#pullrequestreview-{rid}"

        for source, anchor in (("pulls", "discussion_r"), ("issues", "issuecomment-")):
            for item in pages(f"{source}/{number}/comments"):
                login = human(item)
                when = item["created_at"]
                if not login or not start <= when < end:
                    continue
                # The review link already covers its inline comments.
                if item.get("pull_request_review_id") in reviews:
                    continue
                kind = "inline reply" if source == "pulls" else "comment"
                yield when, f"#{number} @{login} {kind}", f"{link}#{anchor}{int(item['id'])}"


def main():
    host, *_ = alerts.settings(os.environ)
    start, end = window()
    print(f"Checking new pandas events [{start}, {end})")
    if start >= end:
        print("No new time window.")
        return
    items = sorted(set(activity(start, end)))
    if os.getenv("PANDAS_TEST_EMAIL") == "true":
        run_id = int(os.environ["GITHUB_RUN_ID"])
        url = f"https://github.com/{CONTROLLER}/actions/runs/{run_id}"
        provider = "Gmail SMTP" if host == "smtp.gmail.com" else "SMTP"
        alerts.send(("Pandas", f"TEST {run_id}",
                     "Test only. Watching #73431, #73372 and #73426.\n" + url), os.environ)
        print(f"{provider} accepted the Pandas TEST {run_id} email.")
    if not items:
        print("No matching activity. No event alert needed.")
        return
    lines = []
    for when, title, link in items:
        local = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(alerts.IST)
        lines.append(f"{local:%Y-%m-%d %H:%M IST}  {title}\n{link}")
    summary = items[0][1] if len(items) == 1 else f"{len(items)} updates"
    alerts.send(("Pandas", summary, "\n\n".join(lines)), os.environ)
    print(f"SMTP accepted one alert covering {len(items)} event(s).")


if __name__ == "__main__":
    main()
