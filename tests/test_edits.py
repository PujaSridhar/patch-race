import os
import tempfile
import unittest

from patchrace.edits import EditError, apply_edits, is_protected, parse_edits

ANSWER = """Plan: fix it.
FILE: app.py
<<<<<<< SEARCH
def add(a, b):
    return a - b
=======
def add(a, b):
    return a + b
>>>>>>> REPLACE
"""


class EditsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "app.py"), "w") as f:
            f.write("def add(a, b):\n    return a - b\n")

    def read(self):
        return open(os.path.join(self.dir, "app.py")).read()

    def test_parse_and_apply(self):
        edits = parse_edits(ANSWER)
        self.assertEqual(len(edits), 1)
        self.assertEqual(apply_edits(self.dir, edits), ["app.py"])
        self.assertIn("a + b", self.read())

    def test_trailing_whitespace_is_tolerated(self):
        answer = ANSWER.replace("    return a - b\n=", "    return a - b   \n=")
        apply_edits(self.dir, parse_edits(answer))
        self.assertIn("a + b", self.read())

    def test_missing_search_text_is_an_error(self):
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits(ANSWER.replace("a - b\n=", "a * b\n=")))

    def test_no_blocks_is_an_error(self):
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits("I think the bug is in add()."))

    def test_test_files_are_protected(self):
        for path in ["tests/test_app.py", "test_app.py", "pkg/tests/x.py", "conftest.py", "src/a.test.ts"]:
            self.assertTrue(is_protected(path), path)
        self.assertFalse(is_protected("app.py"))
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits(ANSWER.replace("FILE: app.py", "FILE: tests/test_app.py")))

    def test_paths_cannot_escape_the_project(self):
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits(ANSWER.replace("FILE: app.py", "FILE: ../app.py")))


class WholeFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        with open(os.path.join(self.dir, "app.py"), "w") as f:
            f.write("def add(a, b):\n    return a - b\n")

    def test_whole_file_answer(self):
        answer = "Plan: fix.\n**FILE: `app.py`**\n```python\ndef add(a, b):\n    return a + b\n```\n"
        edits = parse_edits(answer)
        self.assertTrue(edits[0].whole)
        apply_edits(self.dir, edits)
        self.assertEqual(open(os.path.join(self.dir, "app.py")).read(), "def add(a, b):\n    return a + b\n")

    def test_whole_file_cannot_rewrite_tests_or_create_files(self):
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits("FILE: tests/test_app.py\n```\nx\n```"))
        with self.assertRaises(EditError):
            apply_edits(self.dir, parse_edits("FILE: new.py\n```\nx\n```"))
