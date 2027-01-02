import os
import unittest
from unittest.mock import patch

from scripts import pandas_watch as watch

START = "2027-01-02T10:00:00Z"
END = "2027-01-02T10:15:00Z"
USER = {"login": "reviewer", "type": "User"}
COMMENT = dict(id=5, user=USER, created_at=START, body="not sent")
REMOVED = dict(event="unlabeled", label={"name": "Needs Triage"}, created_at=START)
MAIL = dict(GSOC_SMTP_HOST="example.org", GSOC_SMTP_USER="me@example.org",
            GSOC_SMTP_PASSWORD="fake")


class PandasWatch(unittest.TestCase):
    def events(self, data):
        with patch.object(watch, "pages", side_effect=lambda path: data.get(path, [])):
            return list(watch.activity(START, END))

    def test_removal_at_boundary_and_readdition(self):
        items = self.events({"issues/73431/events": [
            dict(REMOVED, label={"name": "Bug"}), REMOVED, dict(REMOVED, event="labeled"),
            dict(REMOVED, created_at=END)]})
        self.assertEqual(len(items), 1)
        self.assertIn("#73431", items[0][1])

    def test_self_bots_and_old_activity_silent(self):
        self.assertEqual(self.events({"issues/73426/comments": [
            dict(COMMENT, user=dict(USER, login=watch.OWNER.upper())),
            dict(COMMENT, user=dict(USER, type="Bot")), dict(COMMENT, user=None),
            dict(COMMENT, created_at="2027-01-01T00:00:00Z"), dict(COMMENT, created_at=END)]}), [])

    def test_submitted_review_covers_inline_comments(self):
        for state in ("APPROVED", "COMMENTED", "CHANGES_REQUESTED"):
            review = dict(COMMENT, submitted_at=START, state=state)
            events = self.events({"pulls/73372/reviews": [review, dict(review, submitted_at=None)],
                                  "pulls/73372/comments": [dict(COMMENT, pull_request_review_id=5)]})
            self.assertEqual(len(events), 1)
            self.assertIn("pull/73372#pullrequestreview-5", events[0][2])

    def test_comments_and_inline_replies(self):
        events = self.events({"issues/73426/comments": [COMMENT], "pulls/73372/comments": [COMMENT]})
        self.assertIn("73372#discussion_r5", events[0][2])
        self.assertIn("73426#issuecomment-5", events[1][2])
        self.assertNotIn("not sent", str(events))

    def test_pagination(self):
        with patch.object(watch, "get", side_effect=[[COMMENT] * 100, [REMOVED]]) as get:
            self.assertEqual(list(watch.pages("issues/73431/events"))[-1], REMOVED)
            self.assertIn("page=2", get.call_args.args[0])

    @patch.dict(os.environ, GITHUB_RUN_ID="7")
    def test_success_only_cursor_and_initial_floor(self):
        run = dict(workflow_id=22, created_at="2027-01-02T10:17:00Z")
        prior = {"created_at": "2027-01-02T10:02:00Z"}
        for history, start in [([], watch.START), ([prior], START)]:
            with patch.object(watch, "get", side_effect=[run, {"workflow_runs": history}]) as get:
                self.assertEqual(watch.window(), (start, END))
                self.assertIn("status=success", get.call_args.args[0])

    @patch.dict(os.environ, MAIL)
    @patch.object(watch, "window", return_value=(START, END))
    @patch.object(watch.alerts, "send")
    def test_digest_and_retry(self, send, window):
        with patch.object(watch, "pages", return_value=[]):
            watch.main()
            send.assert_not_called()
        events = self.events({"issues/73431/events": [REMOVED], "issues/73426/comments": [COMMENT]})
        with patch.object(watch, "activity", return_value=events + events):
            watch.main()
            send.assert_called_once()
            label, summary, body = send.call_args.args[0]
            self.assertEqual((label, summary), ("Pandas", "2 updates"))
            self.assertIn("15:30 IST", body)
            send.side_effect = watch.alerts.MailFailure("unavailable")
            with self.assertRaises(watch.alerts.MailFailure):
                watch.main()

    @patch.dict(os.environ, MAIL, GITHUB_RUN_ID="1234", PANDAS_TEST_EMAIL="true")
    @patch.object(watch, "window", return_value=(START, END))
    @patch.object(watch.alerts, "send")
    def test_test_message_is_distinct_from_real_events(self, send, window):
        with patch.object(watch, "pages", return_value=[]):
            watch.main()
        send.assert_called_once()
        label, subject, body = send.call_args.args[0]
        self.assertEqual((label, subject), ("Pandas", "TEST 1234"))
        self.assertIn("/actions/runs/1234", body)
        send.reset_mock()
        with patch.object(watch, "activity", return_value=[(START, "#73431 removed", "link")]):
            watch.main()
        self.assertEqual(send.call_count, 2)
        self.assertEqual(send.call_args.args[0][1], "#73431 removed")
