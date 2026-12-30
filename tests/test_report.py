import datetime as dt
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from scripts.report import candidates, link, md, validate, report, Search

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())

def item(n=1, **kwargs):
    return dict({"html_url": f"https://github.com/org/repo/issues/{n}", "title": "Fix bug",
                 "state": "open", "assignees": [], "labels": [{"name": "good first issue"}],
                 "updated_at": "2026-12-29T00:00:00Z"}, **kwargs)

class FakeSearch:
    warnings = []
    def __init__(self):
        self.queries = []
    def get(self, q):
        self.queries.append(q)
        return [] if "is:pr" in q else [item(), item()]

class Tests(unittest.TestCase):
    def test_config(self):
        self.assertEqual(validate(CONFIG), CONFIG)
    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            validate(dict(CONFIG, github_user="bad user"))
    def test_dedup(self):
        self.assertEqual(len(candidates([item(), item()], 5)), 1)
    def test_exclude_assigned_closed_pr_and_invalid_url(self):
        self.assertEqual(candidates([item(1, assignees=[{}]), item(2, state="closed"),
                                     item(3, pull_request={"url": "example"}),
                                     item(4, html_url="https://evil.example")], 5), [])
    def test_rank_and_limit(self):
        self.assertEqual(candidates([item(1, labels=[]), item(2)], 1)[0], item(2))
    def test_untrusted_markup(self):
        self.assertNotIn("<script>", md("<script>@user [x](url)"))
        self.assertNotIn("evil.example", link(item(html_url="https://evil.example")))
    def test_daily_report_and_search_scope(self):
        s = FakeSearch()
        out = report(CONFIG, s, "daily", dt.datetime(2026, 12, 29, tzinfo=dt.timezone.utc))
        self.assertIn("2026-12-28 (inclusive)", out)
        self.assertIn("AI policy status", out)
        self.assertTrue(all("is:public" in q for q in s.queries))
        self.assertTrue(any("status:failure" in q for q in s.queries))
        self.assertTrue(any("status:pending" in q for q in s.queries))
        self.assertTrue(any("review:changes_requested" in q for q in s.queries))
    def test_weekly_range(self):
        out = report(CONFIG, FakeSearch(), "weekly", dt.datetime(2026, 12, 29, tzinfo=dt.timezone.utc))
        self.assertIn("2026-12-23 (inclusive)", out)
    def test_http_failure(self):
        s = Search("not-a-real-token", 1)
        with patch("urllib.request.urlopen", side_effect=OSError("offline")):
            self.assertEqual(s.get("is:public is:pr"), [])
        self.assertTrue(s.failed)
        self.assertTrue(s.warnings)
    def test_pagination_cap(self):
        s = Search("fake", 1)
        with patch("urllib.request.urlopen"), patch("json.load", return_value={
                "items": [item(n) for n in range(50)], "total_count": 80, "incomplete_results": True}):
            self.assertEqual(len(s.get("test")), 50)
        self.assertEqual(len(s.warnings), 2)
        self.assertFalse(s.failed)

if __name__ == "__main__":
    unittest.main()
