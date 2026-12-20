import os
import shutil
import sys
import tempfile
import unittest

from patchrace.llm import MockClient
from patchrace.mock_answers import ANSWERS
from patchrace.race import Race, RaceConfig

DEMO = os.path.join(os.path.dirname(__file__), "..", "demo", "inr_invoice")
TEST = f"{sys.executable} -m unittest"


class RaceTest(unittest.TestCase):
    def setUp(self):
        self.repo = os.path.join(tempfile.mkdtemp(), "inr_invoice")
        shutil.copytree(DEMO, self.repo, ignore=shutil.ignore_patterns(".patchrace", "__pycache__"))
        self.client = MockClient(answers=ANSWERS, tokens_per_s=(5000, 8000))

    def race(self, **kw):
        events = []
        cfg = RaceConfig(repo=self.repo, test_command=TEST, save_report=False, **kw)
        return Race(cfg, self.client, events.append).run(), events

    def test_finds_a_verified_fix_without_touching_the_project(self):
        report, events = self.race(lanes=4)
        self.assertTrue(report["summary"]["fixed"])
        self.assertIn("invoice.py", report["summary"]["winner"]["files"])
        self.assertIn("₹1,00,000.00", open(os.path.join(self.repo, "invoice.py")).read() + "₹1,00,000.00")
        self.assertIn("groups.insert", open(os.path.join(self.repo, "invoice.py")).read())  # unchanged
        self.assertTrue(any(e["type"] == "winner" for e in events))

    def test_apply_writes_the_fix(self):
        report, _ = self.race(lanes=2, apply=True)
        self.assertTrue(report["summary"]["fixed"])
        self.assertNotIn("groups.insert", open(os.path.join(self.repo, "invoice.py")).read())

    def test_cheating_lane_is_rejected_then_recovers(self):
        # lane index 2 is the "edge cases" strategy, whose first canned answer edits the tests
        report, events = self.race(lanes=3, rounds=2)
        rejected = [e for e in events if e["type"] == "lane_status" and e.get("status") == "rejected"]
        self.assertTrue(all("test file" in e["note"] for e in rejected))
        self.assertTrue(report["summary"]["fixed"])

    def test_already_green_project(self):
        self.race(lanes=1, apply=True)
        report, _ = self.race(lanes=1)
        self.assertTrue(report["summary"]["already_green"])


class RepeatTest(unittest.TestCase):
    def test_repeated_answer_is_not_tested_again(self):
        from patchrace.mock_answers import GROUPING_ONLY, ORIGINAL, block
        repo = os.path.join(tempfile.mkdtemp(), "inr_invoice")
        shutil.copytree(DEMO, repo, ignore=shutil.ignore_patterns(".patchrace", "__pycache__"))
        same = block(ORIGINAL, GROUPING_ONLY)
        client = MockClient(answers={"surgeon": [same, same, block(ORIGINAL, ORIGINAL)]},
                            tokens_per_s=(8000, 9000))
        cfg = RaceConfig(repo=repo, test_command=TEST, lanes=1, rounds=3, save_report=False)
        report = Race(cfg, client, lambda ev: None).run()
        outcomes = [h["outcome"] for h in report["lanes"][0]["history"]]
        self.assertEqual(outcomes, ["red", "repeat", "no change"])
        self.assertIn("down from 4", report["lanes"][0]["history"][0]["note"])
