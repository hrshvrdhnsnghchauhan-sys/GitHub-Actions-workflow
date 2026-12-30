import base64
from contextlib import chdir
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import alerts
from scripts import owner_action as oa
from scripts.codex_pipeline import OWNER, CONTROLLER

REPO = "sympy/sympy"
POLICY = "https://github.com/" + REPO + "/blob/main/CONTRIBUTING.md"
SHA = "a" * 40
META = dict(full_name=REPO, private=False, archived=False, default_branch="main")
ISSUE = dict(state="open", locked=False, assignees=[])
FORK = dict(full_name=OWNER + "/sympy", fork=True, parent=META, private=False, default_branch="main")
PR = dict(state="open", user={"login": OWNER}, head={"sha": SHA})
MAIL = dict(GSOC_SMTP_HOST="smtp.example.org", GSOC_SMTP_USER="u@example.org",
            GSOC_SMTP_PASSWORD="fake")


def request(action, **details):
    return dict(operation=action, number="13", repository=REPO, approved="true",
                policy=POLICY, details=json.dumps(details))


class Alerts(unittest.TestCase):
    def setUp(self):
        self.event = dict(repository={"full_name": CONTROLLER}, sender={"login": OWNER},
                          action="in_progress", workflow_run=dict(
                              path=".github/workflows/gsoc-daily.yml", head_branch="main",
                              event="schedule", id=123, head_repository={"full_name": CONTROLLER}))

    def test_lifecycle(self):
        event = self.event
        self.assertEqual(alerts.event_info("workflow_run", event)[1], "started")
        event["action"] = "completed"
        for conclusion in ("success", "failure", "cancelled"):
            event["workflow_run"]["conclusion"] = conclusion
            self.assertIn(conclusion, alerts.event_info("workflow_run", event)[1])

    def test_untrusted(self):
        for attr, value in (("event", "pull_request"), ("head_branch", "other"),
                            ("head_repository", {"full_name": "some/fork"}),
                            ("path", ".github/workflows/gsoc-alerts.yml")):
            with patch.dict(self.event["workflow_run"], {attr: value}):
                self.assertIsNone(alerts.event_info("workflow_run", self.event))

    def test_signal(self):
        self.event.update(changes={"body": {}}, issue=dict(
            title="GSoC Cloud Coding status", number=4, user={"login": OWNER}, state="open",
            body="GSoC status v1 | started | 2026-12-30 08:00:00 IST"))
        self.assertIn("started", alerts.event_info("issues", self.event)[1])
        self.event["sender"]["login"] = "other"
        self.assertIsNone(alerts.event_info("issues", self.event))
        self.event["sender"]["login"] = OWNER
        self.event["issue"]["body"] += "\nBcc: x@example.org"
        self.assertIsNone(alerts.event_info("issues", self.event))

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_email_to_self_only(self, smtp):
        alerts.send(alerts.event_info("workflow_run", self.event), MAIL)
        call = smtp.return_value.__enter__.return_value.send_message.call_args
        self.assertEqual(call.kwargs["to_addrs"], ["u@example.org"])
        self.assertNotIn("fake", call.args[0].as_string())
        self.assertIn("actions/runs/123", call.args[0].get_content())

    @patch("scripts.alerts.smtplib.SMTP")
    def test_tls_first(self, smtp):
        alerts.send(alerts.event_info("workflow_dispatch", self.event), dict(MAIL, GSOC_SMTP_PORT="587"))
        methods = smtp.return_value.__enter__.return_value.method_calls
        self.assertEqual([c[0] for c in methods], ["starttls", "login", "send_message"])

    def test_invalid_config(self):
        for env in ({}, dict(MAIL, GSOC_SMTP_PORT="25"), dict(MAIL, GSOC_SMTP_USER="x@x,y@y")):
            with self.assertRaises(ValueError):
                alerts.send(("Test", "started", "url"), env)


class OwnerActions(unittest.TestCase):
    def setUp(self):
        api = patch.object(oa, "gh_api")
        post = patch.object(oa, "post")
        self.api = api.start()
        self.post = post.start()
        self.addCleanup(post.stop)
        self.addCleanup(api.stop)

    def test_approval_and_policy(self):
        for changes in (dict(approved="false"), dict(policy="https://x.example/"),
                        dict(repository="pandas-dev/pandas",
                             policy="https://github.com/pandas-dev/pandas/blob/main/AGENTS.md")):
            with self.assertRaises(ValueError):
                oa.prepare_action(dict(request("claim", body="hello"), **changes))
        self.api.assert_not_called()

    def test_claim(self):
        self.api.side_effect = [META, ISSUE, []]
        action = oa.prepare_action(request("claim", body="owner text"))
        self.post.assert_not_called()
        action()
        self.post.assert_called_once_with("repos/sympy/sympy/issues/13/comments", body="owner text")

    def test_duplicate_claim(self):
        self.api.side_effect = [META, ISSUE, [{"user": {"login": OWNER}, "body": "text"}]]
        with self.assertRaises(ValueError):
            oa.prepare_action(request("claim", body="text"))

    def test_no_other_assignment(self):
        self.api.side_effect = [META, dict(ISSUE, assignees=[{"login": "other"}])]
        with self.assertRaises(ValueError):
            oa.prepare_action(request("claim", body="text"))

    def test_review(self):
        human = dict(id=555, user=dict(login="reviewer", type="User"), position=2)
        req = request("reply", head=SHA, comment_id=555, body="approved reply")
        self.api.side_effect = [META, PR, [human]]
        oa.prepare_action(req)()
        self.post.assert_called_once_with("repos/sympy/sympy/pulls/13/comments/555/replies", body="approved reply")
        self.api.side_effect = [META, PR, [human, dict(id=556, user=dict(login=OWNER), in_reply_to_id=555)]]
        with self.assertRaises(ValueError):
            oa.prepare_action(req)

    def test_conversation(self):
        self.api.side_effect = [META, PR, [dict(id=20, user=dict(login="reader", type="User"))]]
        oa.prepare_action(request("reply", head=SHA, comment_id=20, body="text", conversation=True))()
        self.post.assert_called_once_with("repos/sympy/sympy/issues/13/comments", body="text")

    def test_head_moved(self):
        self.api.side_effect = [META, PR]
        with self.assertRaises(ValueError):
            oa.prepare_action(request("reply", head="b"*40, comment_id=123, body="text"))

    def test_no_live_approval(self):
        self.api.side_effect = [META, ISSUE]
        with self.assertRaises(ValueError):
            oa.prepare_action(request("push"))

    @patch.object(oa, "queue_entry")
    def test_pr(self, queue):
        commit = dict(sha=SHA, parents=[dict(sha="c"*40)], commit=dict(message="GSoC-tested-patch: " + "b"*64))
        self.api.side_effect = [META, ISSUE, FORK, [], commit, dict(sha="c"*40)]
        req = request("pr", head=SHA, base="c"*40, title="Title", body="AI disclosure")
        oa.prepare_action(req)()
        self.post.assert_called_once_with("repos/sympy/sympy/pulls", head=OWNER+":gsoc-issue-13",
                                          base="main", title="Title", body="AI disclosure")
        self.api.side_effect = [META, ISSUE, FORK, [PR]]
        with self.assertRaises(ValueError):
            oa.prepare_action(req)

    @patch.object(oa, "queue_entry", return_value=dict(setup_command="", test_command="pytest"))
    @patch.object(oa.c, "test_container")
    def test_push_preflight(self, test, queue):
        data = b"diff --git a/test.py b/test.py\n--- a/test.py\n+++ b/test.py\n@@ -1 +1 @@\n-old\n+new\n"
        req = request("push", base=SHA, title="Fix", sha256=hashlib.sha256(data).hexdigest(),
                      patch_b64=base64.b64encode(data).decode())

        def checkout(plan, path):
            subprocess.run(["git", "init", "-q", path], check=True)
            Path(path, "test.py").write_text("old\n")
            subprocess.run(["git", "-C", path, "add", "test.py"], check=True)
            subprocess.run(["git", "-C", path, "-c", "user.name=Test", "-c", "user.email=t@example.org",
                            "commit", "-qm", "Fixture"], check=True)

        with patch.object(oa.c, "checkout", checkout), patch.dict(os.environ, GSOC_PHASE="check"):
            for code in (0, 1):
                self.api.side_effect = [META, ISSUE, FORK, [], dict(sha=SHA)]
                test.side_effect = [1, code]
                with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
                    if code:
                        with self.assertRaises(ValueError):
                            oa.prepare_action(req)
                    else:
                        self.assertTrue(callable(oa.prepare_action(req)))
                        self.assertEqual(Path("patched/test.py").read_text(), "new\n")
        self.post.assert_not_called()

    def test_rerun_blocked(self):
        with patch.object(oa.c, "check_actor"), patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"):
            with self.assertRaises(ValueError):
                oa.main("write")
        self.api.assert_not_called()
