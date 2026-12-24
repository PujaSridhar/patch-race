"""Turn the Python half of QuixBugs into small Patch Race projects.

    git clone https://github.com/jkoppel/QuixBugs /tmp/QuixBugs
    python3 scripts/make_quixbugs.py /tmp/QuixBugs

Each program becomes bench/quixbugs/<name>/ with the buggy <name>.py and a stdlib unittest file in
tests/, so no pytest is needed. Every project is checked twice: the tests must fail on the buggy
program and pass on QuixBugs' correct one. Programs that don't behave that way are left out, and
bench/quixbugs/bugs.json lists the ones kept.

QuixBugs is by James Koppel and others, MIT licensed; its licence is copied next to the projects.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "bench", "quixbugs")
TEST_COMMAND = "python3 -m unittest"

# Test inputs that QuixBugs itself skips because the correct program takes minutes on them.
SLOW = {
    "knapsack": lambda args: args and args[0] == 6404180,
    "levenshtein": lambda args: args and args[0] == "amanaplanacanalpanama",
}
WRAP_LIST = {"kheapsort", "flatten"}       # generators: compare list(result)

JSON_TEMPLATE = '''import copy
import unittest

from {name} import {name}

CASES = {cases}


class {cls}Test(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = {call}
                {check}


if __name__ == "__main__":
    unittest.main()
'''

GRAPH_FOOTER = '''


class QuixBugsTest(unittest.TestCase):
    pass


for _name, _fn in list(globals().items()):
    if _name.startswith("test") and callable(_fn) and not isinstance(_fn, type):
        setattr(QuixBugsTest, _name, (lambda f: lambda self: f())(_fn))


if __name__ == "__main__":
    unittest.main()
'''


def load_cases(src, name):
    path = os.path.join(src, "json_testcases", name + ".json")
    cases = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                args, expected = json.loads(line)
                if not isinstance(args, list):
                    args = [args]
                if name in SLOW and SLOW[name](args):
                    continue
                cases.append([args, expected])
    return cases


def json_test(src, name):
    cases = load_cases(src, name)
    call = f"{name}(*copy.deepcopy(args))"
    if name in WRAP_LIST:
        call = f"list({call})"
    check = "self.assertEqual(got, expected)"
    if name == "sqrt":
        check = "self.assertAlmostEqual(got, expected, delta=args[-1])"
    if name == "hanoi":                     # moves come back as tuples, the test data has lists
        check = "self.assertEqual([list(m) for m in got], expected)"
    cls = "".join(p.title() for p in name.split("_"))
    return JSON_TEMPLATE.format(name=name, cases=repr(cases), cls=cls, call=call, check=check)


def graph_test(src, name):
    text = open(os.path.join(src, "python_testcases", f"test_{name}.py")).read()
    text = re.sub(r"if pytest\.use_correct:\n(?:[ \t]+.*\n)+else:\n((?:[ \t]+.*\n)+)",
                  lambda m: "\n".join(l.strip() for l in m.group(1).splitlines()) + "\n", text)
    text = text.replace("from python_programs.", "from ")
    text = re.sub(r"^import pytest\n", "", text, flags=re.M)
    if "pytest" in text:
        return None
    return "import unittest\n" + text + GRAPH_FOOTER


def build(src, name, program_dir, dest):
    test_src = os.path.join(src, "python_testcases", f"test_{name}.py")
    if not os.path.exists(test_src):
        return "no test file"
    body = open(test_src).read()
    test = json_test(src, name) if "load_json_testcases" in body else graph_test(src, name)
    if test is None:
        return "uses pytest features this converter doesn't handle"
    os.makedirs(os.path.join(dest, "tests"), exist_ok=True)
    shutil.copy(os.path.join(program_dir, name + ".py"), os.path.join(dest, name + ".py"))
    if "from node import" in body or "from node import" in open(os.path.join(program_dir, name + ".py")).read():
        shutil.copy(os.path.join(src, "python_testcases", "node.py"), os.path.join(dest, "node.py"))
    open(os.path.join(dest, "tests", "__init__.py"), "w").close()
    with open(os.path.join(dest, "tests", f"test_{name}.py"), "w") as f:
        f.write(test)
    return None


def passes(dest, timeout=60):
    try:
        r = subprocess.run(TEST_COMMAND.split(), cwd=dest, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0
    except subprocess.TimeoutExpired:
        return False


def main():
    p = argparse.ArgumentParser()
    p.add_argument("quixbugs", help="path to a QuixBugs checkout")
    args = p.parse_args()
    src = os.path.abspath(args.quixbugs)
    names = sorted(f[:-3] for f in os.listdir(os.path.join(src, "python_programs"))
                   if f.endswith(".py") and not f.endswith("_test.py") and f != "node.py")
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    kept, dropped = [], []
    for name in names:
        dest = os.path.join(OUT, name)
        why = build(src, name, os.path.join(src, "python_programs"), dest)
        if not why:
            with tempfile.TemporaryDirectory() as tmp:
                fixed = os.path.join(tmp, name)
                shutil.copytree(dest, fixed)
                shutil.copy(os.path.join(src, "correct_python_programs", name + ".py"),
                            os.path.join(fixed, name + ".py"))
                if not passes(fixed):
                    why = "QuixBugs' correct program doesn't pass the converted tests"
                elif passes(dest, timeout=30):
                    why = "the buggy program already passes"
        if why:
            dropped.append((name, why))
            shutil.rmtree(dest, ignore_errors=True)
            print(f"  left out {name}: {why}")
        else:
            kept.append({"id": f"quixbugs/{name}", "path": f"bench/quixbugs/{name}",
                         "test": TEST_COMMAND, "set": "quixbugs"})
            print(f"  ok {name}")
    with open(os.path.join(OUT, "bugs.json"), "w") as f:
        json.dump(kept, f, indent=1)
        f.write("\n")
    shutil.copy(os.path.join(src, "LICENSE"), os.path.join(OUT, "LICENSE-QuixBugs"))
    print(f"\n{len(kept)} projects in bench/quixbugs, {len(dropped)} left out.")


if __name__ == "__main__":
    sys.exit(main())
