"""Parse and apply SEARCH/REPLACE edit blocks produced by a model.

Format the model is asked to use:

    FILE: path/to/file.py
    <<<<<<< SEARCH
    exact lines from the current file
    =======
    replacement lines
    >>>>>>> REPLACE

Blocks are applied in order. A block whose SEARCH text is not found is an
error, so a model cannot silently "fix" code it never saw.

For small files there is a simpler "whole file" format that small local
models follow far more reliably:

    FILE: path/to/file.py
    ```python
    the complete new contents of the file
    ```
"""
from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass

BLOCK_RE = re.compile(
    r"FILE:\s*(?P<path>[^\n]+?)\s*\n"
    r"(?:```[^\n]*\n)?"
    r"<{5,9} ?SEARCH[^\n]*\n(?P<search>.*?)\n?={5,9}[^\n]*\n(?P<replace>.*?)\n?>{5,9} ?REPLACE",
    re.DOTALL,
)

WHOLE_RE = re.compile(
    r"FILE:\s*(?P<path>[^\n]+?)\s*\n```[^\n]*\n(?P<body>.*?)\n```",
    re.DOTALL,
)

# Files a fix is never allowed to touch: changing the tests is not fixing the code.
PROTECTED_PATTERNS = ["test_*.py", "*_test.py", "tests/*", "*/tests/*", "conftest.py", "*.spec.*", "*.test.*"]


class EditError(Exception):
    pass


@dataclass
class Edit:
    path: str
    search: str
    replace: str
    whole: bool = False      # replace the whole file with `replace`


def _clean_path(raw: str) -> str:
    return raw.strip().strip(" `*'\"").strip()


FENCE_RE = re.compile(r"```[^\n]*\n(?P<body>.*?)\n```", re.DOTALL)


def parse_edits(text: str, default_path: str | None = None) -> list[Edit]:
    """default_path: when only one file may change, a single fenced block with no FILE: line
    is taken as that file's new contents (small models often leave the line out)."""
    edits = []
    for m in BLOCK_RE.finditer(text):
        edits.append(Edit(path=_clean_path(m.group("path")), search=m.group("search"),
                          replace=m.group("replace")))
    if edits:
        return edits
    for m in WHOLE_RE.finditer(text):
        body = m.group("body")
        if "<<<<<<<" in body or ">>>>>>>" in body:
            continue
        edits.append(Edit(path=_clean_path(m.group("path")), search="", replace=body, whole=True))
    if not edits and default_path:
        blocks = [m.group("body") for m in FENCE_RE.finditer(text)]
        if len(blocks) == 1 and "<<<<<<<" not in blocks[0]:
            edits.append(Edit(path=default_path, search="", replace=blocks[0], whole=True))
    return edits


def is_protected(path: str) -> bool:
    norm = path.replace("\\", "/").lstrip("./")
    name = os.path.basename(norm)
    return any(fnmatch.fnmatch(norm, p) or fnmatch.fnmatch(name, p) for p in PROTECTED_PATTERNS)


def _safe_join(root: str, rel: str) -> str:
    full = os.path.realpath(os.path.join(root, rel))
    root_real = os.path.realpath(root)
    if not (full == root_real or full.startswith(root_real + os.sep)):
        raise EditError(f"edit points outside the project: {rel}")
    return full


def _find(haystack: str, needle: str) -> tuple[int, int] | None:
    """Exact match first, then a match that ignores trailing whitespace on each line."""
    i = haystack.find(needle)
    if i >= 0:
        return i, i + len(needle)
    h_lines = haystack.split("\n")
    n_lines = [l.rstrip() for l in needle.strip("\n").split("\n")]
    if not n_lines or n_lines == [""]:
        return None
    stripped = [l.rstrip() for l in h_lines]
    for start in range(len(h_lines) - len(n_lines) + 1):
        if stripped[start:start + len(n_lines)] == n_lines:
            begin = sum(len(l) + 1 for l in h_lines[:start])
            end = begin + sum(len(l) + 1 for l in h_lines[start:start + len(n_lines)]) - 1
            return begin, end
    return None


def apply_edits(root: str, edits: list[Edit]) -> list[str]:
    """Apply edits inside root. Returns the list of changed files. Raises EditError."""
    if not edits:
        raise EditError("no code edits found in the answer (no FILE: block or SEARCH/REPLACE block)")
    changed = []
    for e in edits:
        if is_protected(e.path):
            raise EditError(f"refused: the fix tried to edit a test file ({e.path})")
        full = _safe_join(root, e.path)
        if e.whole:
            if not os.path.exists(full):
                raise EditError(f"file not found: {e.path} (whole-file answers may only change existing files)")
            with open(full, "w", encoding="utf-8") as f:
                f.write(e.replace if e.replace.endswith("\n") else e.replace + "\n")
            if e.path not in changed:
                changed.append(e.path)
            continue
        if e.search.strip() == "" and not os.path.exists(full):
            os.makedirs(os.path.dirname(full) or root, exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(e.replace + ("\n" if not e.replace.endswith("\n") else ""))
            changed.append(e.path)
            continue
        if not os.path.exists(full):
            raise EditError(f"file not found: {e.path}")
        with open(full, encoding="utf-8") as f:
            src = f.read()
        span = _find(src, e.search)
        if span is None:
            raise EditError(f"SEARCH text not found in {e.path}")
        src = src[:span[0]] + e.replace + src[span[1]:]
        with open(full, "w", encoding="utf-8") as f:
            f.write(src)
        if e.path not in changed:
            changed.append(e.path)
    return changed
