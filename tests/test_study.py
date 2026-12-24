import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import study  # noqa: E402
from patchrace.llm import MockClient  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
GCD_FIX = '''FILE: gcd.py
```python
def gcd(a, b):
    if b == 0:
        return a
    else:
        return gcd(b, a % b)
```
'''
KEYS = ["surgeon", "root-cause", "edge-cases", "rewrite"]


def args(**kw):
    base = dict(rounds=2, max_tokens=512, timeout=20.0, edit_format="auto")
    base.update(kw)
    return SimpleNamespace(**base)


class StudyTest(unittest.TestCase):
    def test_bug_list_points_at_real_projects(self):
        bugs = study.load_bugs(["bench/quixbugs/bugs.json"])
        self.assertGreaterEqual(len(bugs), 30)
        for bug in bugs:
            name = os.path.basename(bug["path"])
            self.assertTrue(os.path.exists(os.path.join(bug["path"], name + ".py")), bug["id"])
            self.assertTrue(os.path.exists(os.path.join(bug["path"], "tests", f"test_{name}.py")), bug["id"])

    def test_a_correct_answer_is_recorded_as_fixed(self):
        bug = {"id": "quixbugs/gcd", "path": os.path.join(ROOT, "bench", "quixbugs", "gcd"),
               "test": f"{sys.executable} -m unittest", "set": "quixbugs"}
        client = MockClient(answers={k: [GCD_FIX] for k in KEYS}, tokens_per_s=(5000, 8000))
        before = open(os.path.join(bug["path"], "gcd.py")).read()
        result = study.race_one(client, bug, "mock", 2, args())
        self.assertTrue(result["fixed"])
        self.assertEqual(result["winner_round"], 1)
        self.assertIn("gcd(b, a % b)", result["winner_diff"])
        self.assertEqual(open(os.path.join(bug["path"], "gcd.py")).read(), before)   # project untouched

    def test_failure_labels(self):
        self.assertEqual(study.label_attempt({"outcome": "repeat"}), "repeated answer")
        self.assertEqual(study.label_attempt({"outcome": "rejected", "note": "refused: the fix tried to edit a test file"}),
                         "tried to edit tests")
        self.assertEqual(study.label_attempt({"outcome": "red", "note": "NameError: name 'x' is not defined"}),
                         "broken code")
        self.assertEqual(study.label_attempt({"outcome": "red", "note": "[patch-race] tests timed out after 20s"}),
                         "timeout")
        self.assertEqual(study.label_attempt({"outcome": "red", "note": "AssertionError: 3 != 4"}), "wrong logic")

    def test_finished_races_are_skipped_but_errors_rerun(self):
        out = os.path.join(tempfile.mkdtemp(), "r.jsonl")
        with open(out, "w") as f:
            f.write(json.dumps({"bug": "a", "model": "m", "lanes": 4, "status": "not fixed"}) + "\n")
            f.write(json.dumps({"bug": "b", "model": "m", "lanes": 4, "status": "error"}) + "\n")
        self.assertEqual(study.done_keys(out), {("a", "m", 4)})


if __name__ == "__main__":
    unittest.main()
