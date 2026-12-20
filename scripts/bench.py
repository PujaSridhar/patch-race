"""Run Patch Race several times on a project and report success rate and time to green.

    python scripts/bench.py --repo demo/inr_invoice --test "python -m unittest" --runs 5
    python scripts/bench.py ... --lanes 1      # one attempt at a time, for comparison

Results go to stdout and to bench-results.json. The project itself is never changed.
"""
import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from patchrace.cli import load_dotenv, make_client  # noqa: E402
from patchrace.llm import PROVIDERS, LLMError  # noqa: E402
from patchrace.race import Race, RaceConfig  # noqa: E402


def main():
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--test", required=True)
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--lanes", type=int, default=4)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--provider", choices=list(PROVIDERS), default=os.environ.get("PATCHRACE_PROVIDER", "ollama"))
    p.add_argument("--models", default=os.environ.get("PATCHRACE_MODELS", ""),
                   help='comma-separated, e.g. "qwen2.5-coder:7b,gemini:gemini-2.5-flash"')
    p.add_argument("--mock", action="store_true")
    p.add_argument("--out", default="bench-results.json")
    args = p.parse_args()
    try:
        client = make_client(args)
    except LLMError as e:
        sys.exit(f"Stopped: {e}")

    runs = []
    for i in range(args.runs):
        cfg = RaceConfig(repo=args.repo, test_command=args.test, lanes=args.lanes, rounds=args.rounds,
                         models=[m.strip() for m in args.models.split(",") if m.strip()] or [""],
                         save_report=False)
        try:
            s = Race(cfg, client, lambda ev: None).run()["summary"]
        except LLMError as e:
            sys.exit(f"Stopped: {e}")
        runs.append(s)
        status = f"green in {s['time_to_green']}s" if s["fixed"] else "no fix"
        print(f"run {i + 1}/{args.runs}: {status}, {s['completion_tokens']} tokens, "
              f"models {', '.join(s['served_by']) or '-'}")

    greens = [r["time_to_green"] for r in runs if r["fixed"]]
    result = {
        "provider": getattr(client, "label", ""), "repo": args.repo, "lanes": args.lanes,
        "rounds": args.rounds, "models": args.models or "provider default", "runs": len(runs),
        "fixed": len(greens), "success_rate": round(len(greens) / len(runs), 2) if runs else 0,
        "median_time_to_green_s": round(statistics.median(greens), 2) if greens else None,
        "worst_time_to_green_s": max(greens) if greens else None,
        "median_completion_tokens": statistics.median(r["completion_tokens"] for r in runs) if runs else 0,
        "served_by": sorted({m for r in runs for m in r["served_by"]}),
        "tokens_estimated": any(r["tokens_estimated"] for r in runs),
    }
    print(json.dumps(result, indent=2))
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"result": result, "runs": runs}, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
