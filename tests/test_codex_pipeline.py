import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.codex_pipeline import validate_target, check_paths, patch_digest, approved_manifest, check_actor

REPO = "sympy/sympy"
POLICY = "https://github.com/sympy/sympy/blob/main/CONTRIBUTING.md"

class ApprovalTests(unittest.TestCase):
    def test_valid_target(self):
        validate_target(REPO, 1, POLICY, True, "", "python -m pytest")
    def test_policy_required(self):
        with self.assertRaises(ValueError):
            validate_target(REPO, 1, POLICY, False, "", "pytest")
    def test_external_policy_rejected(self):
        with self.assertRaises(ValueError):
            validate_target(REPO, 1, "https://example.org/policy", True, "", "pytest")
    def test_unlisted_target(self):
        with self.assertRaises(ValueError):
            validate_target("unknown/repo", 1, POLICY, True, "", "pytest")
    def test_bad_issue(self):
        with self.assertRaises(ValueError):
            validate_target(REPO, "-1", POLICY, True, "", "pytest")
    def test_protected_paths(self):
        for p in [".github/workflows/main.yml", "../escape", "AGENTS.md", ".gitmodules", "/tmp/file"]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                check_paths([p])
    def test_source_paths(self):
        check_paths(["src/bug.py", "tests/test_bug.py"])
    def test_actor_denied(self):
        with patch.dict(os.environ, {"GITHUB_ACTOR":"untrusted"}, clear=True), self.assertRaises(ValueError):
            check_actor()
    def test_digest_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "change.patch").write_bytes(b"test patch")
            digest = patch_digest(folder / "change.patch")
            manifest = dict(repo=REPO, issue=1, policy=POLICY, setup="", test="pytest",
                            base="a"*40, branch="main", run_id="123", patch_sha256=digest,
                            patched_exit=0, baseline_exit=1, tests_passed=True)
            path = folder / "manifest.json"
            path.write_text(json.dumps(manifest))
            self.assertEqual(approved_manifest(path, digest, "123"), manifest)
            with self.assertRaises(ValueError):
                approved_manifest(path, "b"*64, "123")
            with self.assertRaises(ValueError):
                approved_manifest(path, digest, "456")
            (folder / "change.patch").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                approved_manifest(path, digest, "123")
    def test_empty_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "empty"
            p.touch()
            with self.assertRaises(ValueError):
                patch_digest(p)
