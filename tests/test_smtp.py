"""Exercise failure paths using only local test doubles and dummy credentials."""
from contextlib import redirect_stdout
import io
import json
import os
import smtplib
import socket
import ssl
import unittest
from unittest.mock import patch

from scripts import alerts

INFO = ("Notification test", "test", alerts.URL)
ENV = dict(GSOC_SMTP_HOST="smtp.example.org", GSOC_SMTP_USER="local@example.org",
           GSOC_SMTP_PASSWORD="sample password only")
EVENT = dict(repository={"full_name": alerts.CONTROLLER}, sender={"login": alerts.OWNER})


class Diagnostics(unittest.TestCase):
    def test_normalization(self):
        gmail = dict(ENV, GSOC_SMTP_HOST=" SMTP.GMAIL.COM\n", GSOC_SMTP_USER=" test@gmail.com ",
                     GSOC_SMTP_PASSWORD="abcd efgh\u00a0ijkl mnop\n")
        self.assertEqual(alerts.settings(gmail), ("smtp.gmail.com", "test@gmail.com", "abcdefghijklmnop", 465))
        self.assertEqual(alerts.settings(ENV)[2], ENV["GSOC_SMTP_PASSWORD"])

    def test_gmail_copy_formatting(self):
        gmail = dict(ENV, GSOC_SMTP_HOST="smtp.gmail.com", GSOC_SMTP_USER="test@gmail.com",
                     GSOC_SMTP_PASSWORD='GSOC_SMTP_PASSWORD="abcd efgh\u200bijkl mnop"')
        self.assertEqual(alerts.settings(gmail)[2], "abcdefghijklmnop")

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_unusual_format_gets_provider_response(self, smtp):
        gmail = dict(ENV, GSOC_SMTP_HOST="smtp.gmail.com", GSOC_SMTP_USER="test@gmail.com")
        server = smtp.return_value.__enter__.return_value
        server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"5.7.8 internal")
        with redirect_stdout(io.StringIO()) as buf, self.assertRaisesRegex(alerts.MailFailure, "SMTP=535"):
            alerts.send(INFO, gmail)
        server.login.assert_called_once_with(gmail["GSOC_SMTP_USER"], gmail["GSOC_SMTP_PASSWORD"])
        self.assertIn("::warning::", buf.getvalue())
        self.assertNotIn(gmail["GSOC_SMTP_PASSWORD"], buf.getvalue())

    def test_configuration_errors_are_safe(self):
        for values, field in [
            (dict(GSOC_SMTP_USER="missing-at"), "USER"),
            (dict(GSOC_SMTP_HOST="https://example.org"), "HOST"),
            (dict(GSOC_SMTP_PORT="bad"), "PORT"),
            (dict(GSOC_SMTP_PASSWORD=""), "PASSWORD"),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(alerts.ConfigurationError, "GSOC_SMTP_"+field):
                alerts.settings(dict(ENV, **values))

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_auth_error_in_job(self, smtp):
        server = smtp.return_value.__enter__.return_value
        server.login.side_effect = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 rejected local@example.org sample password only\n::warning::injected")
        buf = io.StringIO()
        with patch.dict(os.environ, ENV, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_EVENT_PATH="mock", clear=True), \
                patch.object(alerts.Path, "read_text", return_value=json.dumps(EVENT)), \
                redirect_stdout(buf), self.assertRaises(SystemExit) as exit_code:
            alerts.main()
        self.assertEqual(exit_code.exception.code, 1)
        self.assertIn("stage=login error=SMTPAuthenticationError SMTP=535 status=5.7.8", buf.getvalue())
        for sensitive in [*ENV.values(), "injected", "Traceback", "accepted notification"]:
            self.assertNotIn(sensitive, buf.getvalue())
        server.send_message.assert_not_called()

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_connect_failure(self, smtp):
        for error in (socket.gaierror(), ssl.SSLCertVerificationError(), TimeoutError(), ConnectionRefusedError()):
            smtp.side_effect = error
            with self.subTest(error=error), self.assertRaisesRegex(alerts.MailFailure, "stage=connect-TLS"):
                alerts.send(INFO, ENV)

    @patch("scripts.alerts.smtplib.SMTP")
    def test_starttls_failure(self, smtp):
        server = smtp.return_value.__enter__.return_value
        server.starttls.side_effect = smtplib.SMTPNotSupportedError("internal")
        with self.assertRaisesRegex(alerts.MailFailure, "stage=STARTTLS"):
            alerts.send(INFO, dict(ENV, GSOC_SMTP_PORT="587"))
        server.login.assert_not_called()

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_recipient_failure(self, smtp):
        server = smtp.return_value.__enter__.return_value
        server.send_message.side_effect = smtplib.SMTPRecipientsRefused(
            {ENV["GSOC_SMTP_USER"]: (550, b"5.1.1 account private")})
        with self.assertRaisesRegex(alerts.MailFailure, "stage=submit .*SMTP=550 status=5.1.1") as caught:
            alerts.send(INFO, ENV)
        self.assertNotIn("private", str(caught.exception))
        self.assertNotIn("@", str(caught.exception))
        server.send_message.assert_called_once()

    @patch("scripts.alerts.smtplib.SMTP_SSL")
    def test_quit_failure_after_acceptance(self, smtp):
        smtp.return_value.__exit__.side_effect = smtplib.SMTPResponseException(421, b"private")
        with redirect_stdout(io.StringIO()) as buf:
            alerts.send(INFO, ENV)
        self.assertIn("stage=quit", buf.getvalue())
        self.assertNotIn("private", buf.getvalue())
        smtp.return_value.__enter__.return_value.send_message.assert_called_once()
