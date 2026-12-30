"""Send run metadata only. No artifacts, code, logs or free-form event text."""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import json
import os
from pathlib import Path
import re
import smtplib
import ssl

from scripts.codex_pipeline import CONTROLLER, OWNER

IST = timezone(timedelta(hours=5, minutes=30))
URL = "https://github.com/" + CONTROLLER
NAMES = {
    "gsoc-daily.yml": "Daily report",
    "gsoc-weekly.yml": "Weekly report",
    "auto-contribute.yml": "Repository check",
    "gsoc-codex-patch.yml": "Patch preparation",
    "gsoc-submit-pr.yml": "PR submission",
    "gsoc-owner.yml": "Approved action",
}


def event_info(kind, event):
    if event.get("repository", {}).get("full_name") != CONTROLLER:
        return None
    if kind == "workflow_run":
        run = event["workflow_run"]
        path = run["path"].split("@")[0]
        label = NAMES.get(path.removeprefix(".github/workflows/"))
        if (not label or not path.startswith(".github/workflows/") or
                run["head_repository"]["full_name"] != CONTROLLER or run["head_branch"] != "main" or
                run["event"] not in ("push", "schedule", "workflow_dispatch")):
            return None
        if event["action"] == "in_progress":
            phase = "started"
        elif event["action"] == "completed":
            phase = "finished (" + str(run["conclusion"]) + ")"
        else:
            return None
        return label, phase, f"{URL}/actions/runs/{int(run['id'])}"
    if event["sender"]["login"] != OWNER:
        return None
    if kind == "workflow_dispatch":
        return "Notification test", "test", URL + "/actions"
    if kind == "issues":
        issue = event["issue"]
        if (issue.get("title") != "GSoC Cloud Coding status" or issue["user"]["login"] != OWNER
                or issue["state"] != "open" or "body" not in event.get("changes", {})):
            return None
        signal = re.fullmatch(r"GSoC status v1 \| (started|finished|blocked) \| "
                              r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d IST)", (issue["body"] or "").strip())
        if signal:
            return "Cloud coding", " at ".join(signal.groups()), f"{URL}/issues/{int(issue['number'])}"
    return None


def send(info, env):
    label, phase, link = info
    host, user, password = (env.get("GSOC_SMTP_" + name) for name in ("HOST", "USER", "PASSWORD"))
    if not all((host, user, password)):
        raise ValueError("SMTP secrets missing")
    if not re.fullmatch(r"[^\s,;<>@]+@[^\s,;<>@]+", user):
        raise ValueError("Expected one mailbox")
    port = int(env.get("GSOC_SMTP_PORT") or 465)
    if port not in (465, 587):
        raise ValueError("Use port 465 or 587")
    msg = EmailMessage()
    msg["From"] = msg["To"] = user
    msg["Subject"] = f"[GSoC] {label} — {phase}"
    msg.set_content(f"{label} — {phase}\nNotification time {datetime.now(IST):%Y-%m-%d %H:%M IST}\n{link}\n")
    ctx = ssl.create_default_context()
    connection = (smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) if port == 465
                  else smtplib.SMTP(host, port, timeout=20))
    with connection as server:
        if port == 587:
            server.starttls(context=ctx)
        server.login(user, password)
        server.send_message(msg, from_addr=user, to_addrs=[user])


def main():
    kind = os.environ["GITHUB_EVENT_NAME"]
    info = event_info(kind, json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    if not info:
        return
    if kind != "workflow_dispatch" and not all(os.getenv("GSOC_SMTP_" + k)
                                               for k in ("HOST", "USER", "PASSWORD")):
        print("::warning::SMTP is not configured. No mail sent. See README and run the manual email test.")
        return
    try:
        send(info, os.environ)
    except (OSError, ValueError, RuntimeError, smtplib.SMTPException):
        # Never log mail addresses, authentication data or remote SMTP error text.
        print("::error::Email not confirmed. Check GSOC_SMTP_HOST, GSOC_SMTP_USER, "
              "GSOC_SMTP_PASSWORD and TLS settings. See README. No automatic retry.")
        raise SystemExit(1) from None
    print("SMTP server accepted notification. Check your inbox for delivery.")


if __name__ == "__main__":
    main()
