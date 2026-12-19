"""Sandbox copies of the project, test runs, source context and diffs."""
from __future__ import annotations

import difflib
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass

IGNORE = shutil.ignore_patterns(
    ".git", "__pycache__", "*.pyc", ".venv", "venv", "node_modules", ".pytest_cache",
    ".mypy_cache", "dist", "build", "*.egg-info", ".patchrace",
)
SOURCE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".toml", ".cfg", ".json"}
MAX_CONTEXT_CHARS = 60_000
MAX_OUTPUT_CHARS = 6_000


@dataclass
class TestRun:
    passed: bool
    output: str
    seconds: float
    timed_out: bool = False


def copy_project(src: str) -> str:
    dst = tempfile.mkdtemp(prefix="patchrace-")
    target = os.path.join(dst, "project")
    shutil.copytree(src, target, ignore=IGNORE, symlinks=True)
    return target


def remove_copy(path: str) -> None:
    shutil.rmtree(os.path.dirname(path), ignore_errors=True)


def run_tests(cwd: str, command: str, timeout: float = 90.0) -> TestRun:
    start = time.perf_counter()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(
            shlex.split(command), cwd=cwd, capture_output=True, text=True,
            timeout=timeout, env=env,
        )
        out = (proc.stdout + "\n" + proc.stderr).strip()
        return TestRun(proc.returncode == 0, tail(out), time.perf_counter() - start)
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""))
        return TestRun(False, tail(out + f"\n[patch-race] tests timed out after {timeout:.0f}s"),
                       time.perf_counter() - start, timed_out=True)
    except FileNotFoundError as e:
        return TestRun(False, f"[patch-race] could not start the test command: {e}", time.perf_counter() - start)


def tail(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    return text if len(text) <= limit else "...(earlier output cut)...\n" + text[-limit:]


def list_sources(root: str) -> list[str]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in
                             {"node_modules", "__pycache__", "venv", ".venv", "dist", "build"})
        for name in sorted(filenames):
            if os.path.splitext(name)[1] in SOURCE_EXT:
                files.append(os.path.relpath(os.path.join(dirpath, name), root))
    return files


def files_in_output(root: str, output: str) -> list[str]:
    """Project files that the test output mentions (tracebacks, assertion lines)."""
    found = []
    root_real = os.path.realpath(root)
    for m in re.finditer(r'(?:File "|^|\s)([\w./\\-]+\.(?:py|js|ts|go|rs|java|rb))', output, re.M):
        cand = m.group(1)
        full = cand if os.path.isabs(cand) else os.path.join(root, cand)
        full = os.path.realpath(full)
        if full.startswith(root_real + os.sep) and os.path.isfile(full):
            rel = os.path.relpath(full, root_real)
            if rel not in found:
                found.append(rel)
    return found


def build_context(root: str, test_output: str) -> str:
    """Source the model needs: files named in the failure first, then the rest if it fits."""
    mentioned = files_in_output(root, test_output)
    ordered = mentioned + [f for f in list_sources(root) if f not in mentioned]
    parts, used = [], 0
    for rel in ordered:
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                body = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        block = f"FILE: {rel}\n```\n{body}\n```\n"
        if used + len(block) > MAX_CONTEXT_CHARS and parts:
            continue
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def diff_trees(original: str, changed: str, files: list[str]) -> str:
    out = []
    for rel in files:
        a_path, b_path = os.path.join(original, rel), os.path.join(changed, rel)
        a = open(a_path, encoding="utf-8").read().splitlines(keepends=True) if os.path.exists(a_path) else []
        b = open(b_path, encoding="utf-8").read().splitlines(keepends=True) if os.path.exists(b_path) else []
        out.extend(difflib.unified_diff(a, b, f"a/{rel}", f"b/{rel}"))
    return "".join(out)


def copy_back(changed_root: str, original_root: str, files: list[str]) -> None:
    for rel in files:
        dst = os.path.join(original_root, rel)
        os.makedirs(os.path.dirname(dst) or original_root, exist_ok=True)
        shutil.copy2(os.path.join(changed_root, rel), dst)
