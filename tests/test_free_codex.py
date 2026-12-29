import unittest
from unittest.mock import patch
from scripts.free_codex import codex_environment, codex_command, confirm, validate_review_dir

class FreeCodexTests(unittest.TestCase):
    def test_strips_secrets(self):
        env = codex_environment({"PATH":"/bin", "HOME":"/home/user", "OPENAI_API_KEY":"secret",
                                 "GH_TOKEN":"secret", "GITHUB_TOKEN":"secret", "SSH_AUTH_SOCK":"secret"})
        self.assertEqual(env, {"PATH":"/bin", "HOME":"/home/user"})
    def test_login_and_sandbox(self):
        cmd = codex_command()
        self.assertIn('forced_login_method="chatgpt"', cmd)
        self.assertIn("workspace-write", cmd)
        self.assertIn("sandbox_workspace_write.network_access=false", cmd)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", cmd)
        self.assertNotIn("--trust", cmd)
    def test_denied_approval(self):
        with patch("builtins.input", return_value="no"), self.assertRaises(ValueError):
            confirm("Approve?", "SUBMIT")
    def test_explicit_approval(self):
        with patch("builtins.input", return_value="SUBMIT"):
            confirm("Approve?", "SUBMIT")
    def test_invalid_run(self):
        with self.assertRaises(ValueError):
            validate_review_dir("../secret")
