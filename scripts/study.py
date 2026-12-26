"""Race a whole list of bugs and save one result line per race, for the Patch Race study.

    python3 scripts/study.py --bugs bench/quixbugs/bugs.json --models qwen2.5-coder:7b --lanes 1,4
    python3 scripts/study.py --summary --out results/study.jsonl

Every (bug, model, lane count) pair is raced once and appended to --out as JSON. Run it again with
the same --out and it skips what is already there, so a job that hits its time limit can simply be
resubmitted. Projects are never changed: every race works in temporary copies.
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from patchrace.cli import load_dotenv, make_client  # noqa: E402
from patchrace.llm import PROVIDERS, FatalError, LLMError  # noqa: E402
from patchrace.race import Race, RaceConfig  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BROKEN = ("SyntaxError", "IndentationError", "NameError", "TypeError", "AttributeError",
          "ImportError", "ModuleNotFoundError", "ValueError", "IndexError", "KeyError",
          "RecursionError", "ZeroDivisionError", "UnboundLocalError")


def load_bugs(paths):
    bugs = []
    for path in paths:
        base = ROOT if not os.path.isabs(path) else ""
        with open(os.path.join(base, path) if base else path) as f:
            for bug in json.load(f):
                bug = dict(bug)
                if not os.path.isabs(bug["path"]):
                    bug["path"] = os.path.join(ROOT, bug["path"])
                bugs.append(bug)
    return bugs


def label_attempt(entry):
    """A rough failure type for one round, from what Patch Race recorded."""
    outcome = entry.get("outcome")
    note = entry.get("note") or ""
    if outcome == "green":
        return "fixed"
    if outcome in ("repeat", "no change"):
        return "repeated answer"
    if outcome == "rejected":
        return "tried to edit tests" if "test file" in note else "unusable answer"
    if "timed out" in note:
        return "timeout"
    if any(k in note for k in BROKEN):
        return "broken code"
    return "wrong logic"


def summarize_lane(lane):
    labels = [label_attempt(h) for h in lane["history"]]
    return {"lane": lane["lane"], "status": lane["status"], "rounds": lane["rounds"],
            "served_by": lane["served_by"], "completion_tokens": lane["completion_tokens"],
            "labels": labels, "final": labels[-1] if labels else lane["status"],
            "note": (lane.get("note") or "")[:300]}


def done_keys(out):
    keys = set()
    if os.path.exists(out):
        with open(out) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("status") != "error":
                    keys.add((r["bug"], r["model"], r["lanes"]))
    return keys


def race_one(client, bug, model, lanes, args):
    cfg = RaceConfig(repo=bug["path"], test_command=bug.get("test", "python3 -m unittest"),
                     lanes=lanes, models=[model], rounds=args.rounds, max_tokens=args.max_tokens,
                     test_timeout=args.timeout, apply=False, save_report=False,
                     edit_format=args.edit_format)
    started = time.time()
    try:
        report = Race(cfg, client, lambda ev: None).run()
    except FatalError:
        raise
    except LLMError as e:
        return {"status": "error", "error": str(e)[:500], "wall_seconds": round(time.time() - started, 2)}
    s = report["summary"]
    winner = s.get("winner") or {}
    return {
        "status": "fixed" if s["fixed"] else ("already green" if s["already_green"] else "not fixed"),
        "fixed": s["fixed"], "time_to_green": s["time_to_green"], "wall_seconds": s["wall_seconds"],
        "sequential_seconds": s["sequential_seconds"], "completion_tokens": s["completion_tokens"],
        "prompt_tokens": s["prompt_tokens"], "served_by": s["served_by"],
        "winner_lane": winner.get("lane"), "winner_round": winner.get("round"),
        "winner_diff": (winner.get("diff") or "")[:4000], "edit_format": report.get("edit_format"),
        "lanes_detail": [summarize_lane(l) for l in report["lanes"]],
    }


def summary(out):
    if not os.path.exists(out):
        print(f"No results yet: {out} doesn't exist. Start a run with: sbatch scripts/study.sbatch")
        return
    rows = {}
    with open(out) as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            rows.setdefault((r.get("set", "?"), r["model"], r["lanes"]), []).append(r)
    if not rows:
        print("No results yet.")
        return
    print(f"{'set':<14} {'model':<22} {'lanes':>5} {'fixed':>9} {'median s':>9} {'errors':>6}")
    for (bug_set, model, lanes), rs in sorted(rows.items()):
        ok = [r for r in rs if r.get("fixed")]
        times = [r["time_to_green"] for r in ok if r.get("time_to_green") is not None]
        errors = sum(1 for r in rs if r.get("status") == "error")
        med = f"{statistics.median(times):.1f}" if times else "-"
        print(f"{bug_set:<14} {model:<22} {lanes:>5} {len(ok):>4}/{len(rs):<4} {med:>9} {errors:>6}")
    labels = {}
    for rs in rows.values():
        for r in rs:
            if not r.get("fixed"):
                for lane in r.get("lanes_detail", []):
                    for lab in lane["labels"]:
                        labels[lab] = labels.get(lab, 0) + 1
    if labels:
        print("\nFailed attempts by type: " + ", ".join(f"{k} {v}" for k, v in
                                                       sorted(labels.items(), key=lambda kv: -kv[1])))


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bugs", default="bench/quixbugs/bugs.json", help="comma-separated bug lists")
    p.add_argument("--models", default=os.environ.get("PATCHRACE_MODELS", "qwen2.5-coder:7b"),
                   help="comma-separated; each model races every bug on its own")
    p.add_argument("--lanes", default="1,4", help="comma-separated lane counts to compare")
    p.add_argument("--rounds", type=int, default=6)
    p.add_argument("--max-tokens", type=int, default=2048)
    p.add_argument("--timeout", type=float, default=20.0, help="seconds per test run; some buggy programs loop forever")
    p.add_argument("--format", dest="edit_format", choices=["auto", "whole", "search"], default="auto")
    p.add_argument("--provider", choices=list(PROVIDERS), default=os.environ.get("PATCHRACE_PROVIDER", "ollama"))
    p.add_argument("--only", default="", help="race only bugs whose id contains this text")
    p.add_argument("--limit", type=int, default=0, help="race at most this many bugs")
    p.add_argument("--out", default="results/study.jsonl")
    p.add_argument("--mock", action="store_true", help="no model calls, for testing the pipeline")
    p.add_argument("--summary", action="store_true", help="only print the table for --out")
    args = p.parse_args()

    if args.summary:
        summary(args.out)
        return 0

    bugs = load_bugs([b.strip() for b in args.bugs.split(",") if b.strip()])
    if args.only:
        bugs = [b for b in bugs if args.only in b["id"]]
    if args.limit:
        bugs = bugs[:args.limit]
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    lane_counts = [int(x) for x in args.lanes.split(",") if x.strip()]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    done = done_keys(args.out)
    try:
        client = make_client(args)
    except LLMError as e:
        sys.exit(f"Stopped: {e}")

    todo = [(b, m, n) for m in models for n in lane_counts for b in bugs if (b["id"], m, n) not in done]
    print(f"{len(bugs)} bugs x {len(models)} models x {len(lane_counts)} lane counts: "
          f"{len(todo)} races to run, {len(done)} already in {args.out}", flush=True)
    for i, (bug, model, lanes) in enumerate(todo, 1):
        try:
            result = race_one(client, bug, model, lanes, args)
        except FatalError as e:
            print(f"Stopped: {e}", flush=True)
            summary(args.out)
            return 2
        row = {"bug": bug["id"], "set": bug.get("set", ""), "model": model, "lanes": lanes,
               "rounds": args.rounds, "provider": getattr(client, "label", ""),
               "time": time.strftime("%Y-%m-%dT%H:%M:%S"), **result}
        with open(args.out, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        shown = (f"green in {row['time_to_green']}s (round {row['winner_round']})" if row.get("fixed")
                 else row["status"])
        print(f"[{i}/{len(todo)}] {bug['id']:<36} {model} x{lanes}: {shown}", flush=True)
    summary(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
