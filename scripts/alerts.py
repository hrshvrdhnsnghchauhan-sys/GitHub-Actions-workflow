"""Send run metadata only. No artifacts, code, logs or free-form event text."""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import json
import os
from pathlib import Path
import re
import smtplib
import socket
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


class ConfigurationError(ValueError):
    """Only fixed messages with setting names may be logged."""


class MailFailure(Exception):
    """Safe diagnostic without the original SMTP text."""


def settings(env):
    host, user, password = (env.get("GSOC_SMTP_" + k) or "" for k in ("HOST", "USER", "PASSWORD"))
    host, user = host.strip().lower(), user.strip()
    if not host:
        raise ConfigurationError("Missing GSOC_SMTP_HOST")
    if not user:
        raise ConfigurationError("Missing GSOC_SMTP_USER")
    if not password.strip():
        raise ConfigurationError("Missing GSOC_SMTP_PASSWORD")
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ConfigurationError("GSOC_SMTP_HOST must contain only the SMTP hostname")
    if not re.fullmatch(r"[^\s,;<>@]+@[^\s,;<>@]+", user) or not user.isascii():
        raise ConfigurationError("GSOC_SMTP_USER must be one full email address")
    port = (env.get("GSOC_SMTP_PORT") or "").strip() or "465"
    if port not in ("465", "587"):
        raise ConfigurationError("GSOC_SMTP_PORT must be 465 or 587")
    if host == "smtp.gmail.com":
        # Google displays app passwords in groups. Never alter other providers' passwords.
        clean = password.strip().removeprefix("GSOC_SMTP_PASSWORD=").strip()
        if len(clean) > 1 and clean[0] == clean[-1] and clean[0] in ("'", '"', "`"):
            clean = clean[1:-1]
        compact = re.sub(r"[\s\u200b\ufeff]", "", clean)
        if re.fullmatch(r"[A-Za-z0-9]{16}", compact):
            if compact != password:
                print("SMTP configuration: removed Gmail app password copy formatting.")
            password = compact
        elif user.lower().endswith(("@gmail.com", "@googlemail.com")):
            # Only the provider can validate the credential. Do not alter unknown formats.
            print("::warning::GSOC_SMTP_PASSWORD does not match the usual Gmail app password format.")
    return host, user, password, int(port)


def diagnostic(stage, exc):
    """Never log exception strings, server replies, recipient keys or tracebacks."""
    code, reply = None, b""
    if isinstance(exc, smtplib.SMTPResponseException):
        code, reply = exc.smtp_code, exc.smtp_error
    elif isinstance(exc, smtplib.SMTPRecipientsRefused) and exc.recipients:
        code, reply = next(iter(exc.recipients.values()))
    fields = [f"stage={stage}", f"error={type(exc).__name__}"]
    if isinstance(code, int) and 100 <= code <= 599:
        fields.append(f"SMTP={code}")
        if isinstance(reply, bytes):
            match = re.match(rb"([245]\.\d{1,3}\.\d{1,3})(?:\s|$)", reply)
            if match:
                fields.append("status=" + match[1].decode("ascii"))
    if isinstance(exc, ssl.SSLCertVerificationError):
        hint = "TLS certificate verification failed. Check the provider hostname and trust chain."
    elif isinstance(exc, ssl.SSLError):
        hint = "TLS negotiation failed. Check the provider port and encryption mode."
    elif isinstance(exc, socket.gaierror):
        hint = "DNS lookup failed. Check GSOC_SMTP_HOST."
    elif isinstance(exc, TimeoutError):
        hint = "Timed out waiting for the SMTP service."
    elif isinstance(exc, ConnectionRefusedError):
        hint = "Server refused the connection. Check SMTP host and port."
    elif isinstance(exc, smtplib.SMTPAuthenticationError) and code in (534, 535):
        hint = "Login rejected. Check account security and the app password for GSOC_SMTP_USER."
    elif isinstance(code, int) and 400 <= code < 500:
        hint = "Temporary provider error. Check availability or quota before retrying."
    elif isinstance(exc, smtplib.SMTPRecipientsRefused):
        hint = "The provider refused the recipient."
    elif isinstance(exc, smtplib.SMTPSenderRefused):
        hint = "The provider refused the sender."
    elif isinstance(exc, smtplib.SMTPDataError):
        hint = "The provider rejected the message."
    else:
        hint = "Check provider settings for this stage."
    return " ".join(fields) + ". " + hint


def send(info, env):
    label, phase, link = info
    host, user, password, port = settings(env)
    stage = "message"
    try:
        msg = EmailMessage()
        msg["From"] = msg["To"] = user
        msg["Subject"] = f"[GSoC] {label} — {phase}"
        msg.set_content(f"{label} — {phase}\nNotification time {datetime.now(IST):%Y-%m-%d %H:%M IST}\n{link}\n")
        stage = "TLS-setup"
        ctx = ssl.create_default_context()
        stage = "connect-TLS" if port == 465 else "connect"
        print(f"SMTP configuration OK. Connecting on port {port}.")
        connection = (smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) if port == 465
                      else smtplib.SMTP(host, port, timeout=20))
        with connection as server:
            if port == 587:
                stage = "STARTTLS"
                server.starttls(context=ctx)
            stage = "login"
            print("SMTP TLS established. Authenticating.")
            server.login(user, password)
            stage = "submit"
            print("SMTP login succeeded. Submitting notification.")
            server.send_message(msg, from_addr=user, to_addrs=[user])
            stage = "quit"
    except Exception as exc:
        if stage == "quit":
            # DATA was accepted. A failed QUIT should not cause a duplicate message.
            print("::warning::SMTP cleanup failed after acceptance. " + diagnostic(stage, exc))
            return
        raise MailFailure(diagnostic(stage, exc)) from None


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
    except ConfigurationError as exc:
        print(f"::error::SMTP stage=configuration. {exc}.")
        raise SystemExit(1) from None
    except MailFailure as exc:
        print(f"::error::Email not confirmed. {exc}")
        raise SystemExit(1) from None
    print("SMTP server accepted notification. Check your inbox for delivery.")


if __name__ == "__main__":
    main()
