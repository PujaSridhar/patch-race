"""The race: parallel fix attempts, each verified by the project's real tests."""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Callable

from . import workspace
from .edits import EditError, apply_edits, parse_edits
from .llm import Completion, FatalError, LLMError, Stopped


@dataclass
class Strategy:
    key: str
    name: str
    brief: str
    temperature: float


STRATEGIES = [
    Strategy("surgeon", "Surgeon",
             "Make the smallest possible change to the source that makes every failing test pass.", 0.2),
    Strategy("root-cause", "Root cause",
             "Work out the single underlying cause behind all the failures and fix that, once, properly.", 0.3),
    Strategy("edge-cases", "Edge cases",
             "Read every assertion in the failing tests and make sure signs, rounding, empty and boundary "
             "inputs are all handled.", 0.5),
    Strategy("rewrite", "Rewrite",
             "Rewrite the faulty function cleanly from its docstring and the tests if that is simpler "
             "than patching it.", 0.7),
]

SYSTEM_PROMPT = """You are one racer in Patch Race. Several engineers are fixing the same failing tests at the \
same time. The first fix that makes the project's full test command pass wins, so be fast and be right.

Your approach: {brief}

Rules:
- Change source code only. Never edit, delete or skip tests; edits to test files are rejected.
{format_rules}"""

SEARCH_RULES = """- Answer with at most one short line of plan, then only edit blocks in exactly this format:

FILE: relative/path/to/file.py
<<<<<<< SEARCH
lines copied exactly from the current file
=======
the new lines
>>>>>>> REPLACE

- SEARCH must match the original file character for character, including indentation.
- Use as many blocks as you need. Do not wrap blocks in markdown fences."""

WHOLE_RULES = """- Answer with at most one short line of plan, then, for each file you change, its COMPLETE new \
contents in exactly this format:

FILE: relative/path/to/file.py
```
the whole file, from its first line to its last
```

- Files you may change: {editable}
- Write out every line of each file you change, not only the changed part. Nothing after the last fence."""

USER_PROMPT = """Test command: {command}
{checks}
The tests fail with this output:
{output}

Project files:
{context}"""

RETRY_PROMPT = """That answer was applied to the ORIGINAL files and the tests still fail. {progress}
{checks}
Test output:
{output}

Before writing code, work out in one or two sentences why your change did not satisfy the failing \
checks above. Then send a complete new answer, in the same format, against the ORIGINAL files shown earlier."""

REPEAT_PROMPT = """That is the same code as one of your earlier attempts, which already failed these checks:
{checks}
Take a clearly different approach. Send a complete new answer, in the same format, against the ORIGINAL files."""

REJECT_PROMPT = """That answer could not be applied: {error}
Send a complete new answer, in exactly the required format, against the ORIGINAL files shown earlier."""

def failing_checks(output: str, limit: int = 12) -> str:
    """The assertion lines from the test output, listed up front so a small model sees every
    expectation it has to meet, not only the first one."""
    keys = ("AssertionError", "assert ", "Expected", "expected", "!=", "Error:")
    lines = []
    for line in output.splitlines():
        line = line.strip()
        if line and any(k in line for k in keys) and not line.startswith(("File ", "Traceback")):
            if line not in lines:
                lines.append(line[:300])
    if not lines:
        return ""
    return "\nFailing checks (every one must pass):\n" + "\n".join("- " + l for l in lines[:limit]) + "\n"


def count_failures(output: str):
    """Number of failing tests in unittest or pytest output, or None if it can't tell."""
    import re
    m = re.search(r"FAILED \(([^)]*)\)", output)                      # unittest
    if m:
        return sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", m.group(1)))
    m = re.findall(r"(\d+) (?:failed|errors?)\b", output)               # pytest
    return sum(int(n) for n in m) if m else None


def progress_note(before, after) -> str:
    if before is None or after is None:
        return ""
    if after == before:
        return f"Your change made no difference: the same {after} failing tests still fail."
    if after > before:
        return f"Your change made it worse: {after} tests fail now, {before} failed before."
    return f"Progress: {after} tests still fail, down from {before}."


WHOLE_FILE_LIMIT = 12_000   # chars of editable source under which whole-file answers are used


@dataclass
class LaneResult:
    lane: int
    strategy: str
    model: str
    served_by: list = field(default_factory=list)
    status: str = "waiting"          # waiting | writing | testing | retry | passed | failed | stopped | error
    rounds: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tokens_estimated: bool = False
    model_seconds: float = 0.0
    test_seconds: float = 0.0
    peak_tokens_per_s: float = 0.0
    finished_at: float = 0.0
    note: str = ""
    history: list = field(default_factory=list)   # one entry per round: outcome, note, the model's answer


@dataclass
class RaceConfig:
    repo: str
    test_command: str
    lanes: int = 4
    models: list = field(default_factory=lambda: [""])   # "" = the provider's default model
    rounds: int = 3
    max_tokens: int = 8192
    test_timeout: float = 90.0
    apply: bool = False
    save_report: bool = True
    keep_winner: bool = False      # leave the winning sandbox in place so a UI can apply it later
    edit_format: str = "auto"      # auto | whole | search


class Race:
    def __init__(self, config: RaceConfig, client, emit: Callable[[dict], None]):
        self.cfg = config
        self.client = client
        self.emit_fn = emit
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.winner: dict | None = None
        self.results: list[LaneResult] = []
        self.winner_copy = None
        self.fatal: Exception | None = None
        self.started = 0.0

    def emit(self, kind: str, **data):
        data["type"] = kind
        data["t"] = round(time.perf_counter() - self.started, 3) if self.started else 0.0
        self.emit_fn(data)

    # ------------------------------------------------------------------ main
    def run(self) -> dict:
        cfg = self.cfg
        repo = os.path.abspath(cfg.repo)
        if hasattr(self.client, "prepare"):
            self.client.prepare(cfg.models)        # a missing key fails here, before any work
        self.started = time.perf_counter()
        self.emit("race_start", repo=repo, command=cfg.test_command, lanes=cfg.lanes,
                  models=cfg.models, provider=getattr(self.client, "label", ""))

        base = workspace.copy_project(repo)
        try:
            baseline = workspace.run_tests(base, cfg.test_command, cfg.test_timeout)
            self.emit("baseline", passed=baseline.passed, output=baseline.output,
                      seconds=round(baseline.seconds, 2))
            if baseline.passed:
                report = self._report(repo, baseline, None)
                self.emit("race_end", **report["summary"])
                return report
            context = workspace.build_context(base, baseline.output)
            self.format_rules, self.edit_format = self._choose_format(base, baseline.output)
            self.emit("edit_format", format=self.edit_format)
        finally:
            workspace.remove_copy(base)

        self.race_clock = time.perf_counter()
        threads = []
        for i in range(cfg.lanes):
            strategy = STRATEGIES[i % len(STRATEGIES)]
            model = cfg.models[i % len(cfg.models)]
            res = LaneResult(lane=i, strategy=strategy.name, model=model)
            self.results.append(res)
            t = threading.Thread(target=self._lane, args=(res, strategy, repo, baseline.output, context),
                                 daemon=True)
            threads.append(t)
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if self.fatal:
            raise self.fatal
        if self.results and all(r.status == "error" for r in self.results):
            raise LLMError("every lane failed, first error: " + self.results[0].note)

        if self.winner and cfg.apply:
            workspace.copy_back(self.winner["_copy"], repo, self.winner["files"])
            self.emit("applied", files=self.winner["files"])
        self.winner_copy = None
        if self.winner:
            copy = self.winner.pop("_copy")
            if self.cfg.keep_winner and not cfg.apply:
                self.winner_copy = copy
            else:
                workspace.remove_copy(copy)

        report = self._report(repo, baseline, self.winner)
        self.emit("race_end", **report["summary"])
        return report

    def _choose_format(self, root: str, output: str):
        """Whole-file answers when the project's source is small (much easier for small models)."""
        from .edits import is_protected
        code_ext = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb")
        editable = [f for f in workspace.list_sources(root)
                    if f.endswith(code_ext) and not is_protected(f) and os.path.basename(f) != "__init__.py"]
        size = sum(os.path.getsize(os.path.join(root, f)) for f in editable)
        fmt = self.cfg.edit_format
        if fmt == "auto":
            fmt = "whole" if editable and size <= WHOLE_FILE_LIMIT else "search"
        if fmt == "whole":
            names = ", ".join(editable) if editable else "the source files shown (not tests)"
            self.default_path = editable[0] if len(editable) == 1 else None
            return WHOLE_RULES.format(editable=names), "whole"
        return SEARCH_RULES, "search"

    # ------------------------------------------------------------------ lane
    def _lane(self, res: LaneResult, strategy: Strategy, repo: str, failure: str, context: str):
        base_messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(brief=strategy.brief,
                                                               format_rules=self.format_rules)},
            {"role": "user", "content": USER_PROMPT.format(
                command=self.cfg.test_command, checks=failing_checks(failure), output=failure,
                context=context)},
        ]
        # Only the latest attempt and its feedback are carried into the next round, so the prompt
        # stays the same size every round (small local models silently drop the start otherwise).
        messages = list(base_messages)
        baseline_failures = count_failures(failure)
        seen_attempts = set()   # contents of earlier attempts, to catch a model repeating itself
        self.emit("lane_start", lane=res.lane, strategy=strategy.name, model=res.model)
        copy = None
        try:
            for round_no in range(1, self.cfg.rounds + 1):
                if self.stop.is_set():
                    raise Stopped()
                res.rounds = round_no
                res.status = "writing"
                self.emit("lane_status", lane=res.lane, status="writing", round=round_no)

                def on_token(piece, tokens, elapsed, _round=round_no):
                    rate = tokens / elapsed if elapsed > 0.05 else 0.0
                    self.emit("token", lane=res.lane, text=piece, tokens=tokens, tps=round(rate),
                              round=_round)

                # warm up on retries: a model at low temperature tends to repeat its failed answer
                temperature = min(1.0, strategy.temperature + 0.35 * (round_no - 1))
                comp: Completion = self.client.stream(
                    messages, res.model, temperature, self.cfg.max_tokens,
                    on_token, self.stop.is_set, tag=strategy.key)
                res.prompt_tokens += comp.prompt_tokens
                res.completion_tokens += comp.completion_tokens
                res.tokens_estimated = res.tokens_estimated or comp.tokens_estimated
                res.model_seconds += comp.seconds
                res.peak_tokens_per_s = max(res.peak_tokens_per_s, comp.tokens_per_s)
                if comp.served_by and comp.served_by not in res.served_by:
                    res.served_by.append(comp.served_by)
                self.emit("lane_answer", lane=res.lane, round=round_no, served_by=comp.served_by,
                          tokens=comp.completion_tokens, estimated=comp.tokens_estimated,
                          tps=round(comp.tokens_per_s), first_token_s=round(comp.first_token_s, 2),
                          seconds=round(comp.seconds, 2))
                last_answer = comp.text
                excerpt = comp.text[:20000]   # kept whole in the report, for `patchrace last`

                if copy:
                    workspace.remove_copy(copy)
                copy = workspace.copy_project(repo)
                try:
                    changed = apply_edits(copy, parse_edits(
                        comp.text, default_path=getattr(self, "default_path", None)))
                except EditError as e:
                    res.status = "retry"
                    res.history.append({"round": round_no, "outcome": "rejected", "note": str(e),
                                        "answer": excerpt})
                    self.emit("lane_status", lane=res.lane, status="rejected", round=round_no, note=str(e))
                    messages = base_messages + [
                        {"role": "assistant", "content": last_answer},
                        {"role": "user", "content": REJECT_PROMPT.format(error=e)}]
                    continue

                diff = workspace.diff_trees(repo, copy, changed)
                attempt = diff.strip()
                if not attempt or attempt in seen_attempts:
                    kind = "no change" if not attempt else "repeat"
                    note = ("the answer left the code exactly as it was" if not attempt
                            else "same code as an earlier attempt that failed; tests not run again")
                    res.status = "retry"
                    res.history.append({"round": round_no, "outcome": kind, "note": note, "answer": excerpt})
                    self.emit("lane_status", lane=res.lane, status="rejected", round=round_no, note=note)
                    messages = base_messages + [
                        {"role": "assistant", "content": last_answer},
                        {"role": "user", "content": REPEAT_PROMPT.format(checks=failing_checks(failure))}]
                    continue
                seen_attempts.add(attempt)

                if self.stop.is_set():
                    raise Stopped()
                res.status = "testing"
                self.emit("lane_status", lane=res.lane, status="testing", round=round_no, files=changed)
                run = workspace.run_tests(copy, self.cfg.test_command, self.cfg.test_timeout)
                res.test_seconds += run.seconds
                if run.passed:
                    res.history.append({"round": round_no, "outcome": "green", "files": changed})
                    with self.lock:
                        if self.winner is None:
                            res.status = "passed"
                            res.finished_at = time.perf_counter() - self.race_clock
                            self.winner = {
                                "lane": res.lane, "strategy": strategy.name, "model": res.model,
                                "served_by": res.served_by, "round": round_no, "files": changed,
                                "diff": workspace.diff_trees(repo, copy, changed),
                                "seconds": round(res.finished_at, 2), "test_output": run.output,
                                "_copy": copy,
                            }
                            copy = None
                            self.stop.set()
                            self.emit("winner", **{k: v for k, v in self.winner.items() if k != "_copy"})
                            return
                    raise Stopped()
                res.status = "retry"
                progress = progress_note(baseline_failures, count_failures(run.output))
                res.history.append({"round": round_no, "outcome": "red", "files": changed,
                                    "note": (progress + "\n" + (failing_checks(run.output).strip()
                                             or run.output[-800:])).strip(),
                                    "diff": diff[:20000], "answer": excerpt})
                self.emit("lane_status", lane=res.lane, status="red", round=round_no, output=run.output)
                messages = base_messages + [
                    {"role": "assistant", "content": last_answer},
                    {"role": "user", "content": RETRY_PROMPT.format(
                        progress=progress, checks=failing_checks(run.output), output=run.output)}]

            res.status = "failed"
            res.note = f"no passing fix in {self.cfg.rounds} rounds"
            self.emit("lane_status", lane=res.lane, status="failed", note=res.note)
        except FatalError as e:
            res.status = "error"
            res.note = str(e)
            self.fatal = e
            self.stop.set()
            self.emit("lane_status", lane=res.lane, status="error", note=str(e))
        except Stopped:
            res.status = "stopped"
            self.emit("lane_status", lane=res.lane, status="stopped")
        except LLMError as e:
            res.status = "error"
            res.note = str(e)
            self.emit("lane_status", lane=res.lane, status="error", note=str(e))
        except Exception as e:  # keep one broken lane from killing the race
            res.status = "error"
            res.note = f"{type(e).__name__}: {e}"
            self.emit("lane_status", lane=res.lane, status="error", note=res.note)
        finally:
            if res.finished_at == 0.0:
                res.finished_at = time.perf_counter() - self.race_clock
            if copy:
                workspace.remove_copy(copy)

    # ---------------------------------------------------------------- report
    def _report(self, repo, baseline, winner) -> dict:
        wall = time.perf_counter() - self.started
        lanes = [asdict(r) for r in self.results]
        total_out = sum(r.completion_tokens for r in self.results)
        total_in = sum(r.prompt_tokens for r in self.results)
        one_by_one = sum(r.model_seconds + r.test_seconds for r in self.results)
        summary = {
            "fixed": winner is not None,
            "already_green": baseline.passed,
            "wall_seconds": round(wall, 2),
            "time_to_green": winner["seconds"] if winner else None,
            "sequential_seconds": round(one_by_one, 2),
            "prompt_tokens": total_in,
            "completion_tokens": total_out,
            "tokens_estimated": any(r.tokens_estimated for r in self.results),
            "served_by": sorted({m for r in self.results for m in r.served_by}),
            "provider": getattr(self.client, "label", ""),
            "winner": {k: v for k, v in (winner or {}).items() if k != "_copy"} or None,
        }
        report = {"summary": summary, "lanes": lanes, "command": self.cfg.test_command,
                  "edit_format": getattr(self, "edit_format", None),
                  "baseline_output": baseline.output}
        if self.cfg.save_report:
            out_dir = os.path.join(repo, ".patchrace")
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, time.strftime("run-%Y%m%d-%H%M%S.json"))
            with open(path, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            summary["report_path"] = path
        return report
