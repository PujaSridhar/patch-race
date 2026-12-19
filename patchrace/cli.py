"""Command line: `patchrace run`, `patchrace serve`, `patchrace check`."""
from __future__ import annotations

import argparse
import os
import sys
import time

from . import __version__
from .llm import FireworksClient, LLMError, MockClient
from .mock_answers import ANSWERS
from .race import Race, RaceConfig

GREEN, RED, DIM, BOLD, RESET = "\033[32m", "\033[31m", "\033[2m", "\033[1m", "\033[0m"


def load_dotenv(path: str = ".env") -> None:
    for candidate in (path, os.path.join(os.path.dirname(__file__), "..", ".env")):
        if os.path.isfile(candidate):
            with open(candidate, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, _, value = line.partition("=")
                        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
            return


def make_client(args):
    if args.mock:
        return MockClient(answers=ANSWERS)
    return FireworksClient(os.environ.get("FIREWORKS_API_KEY", ""))


def add_race_args(p):
    p.add_argument("--repo", default=".", help="project folder to fix (default: current folder)")
    p.add_argument("--test", dest="test_command", required=True,
                   help='test command, e.g. "python -m pytest -x" or "npm test"')
    p.add_argument("--lanes", type=int, default=int(os.environ.get("PATCHRACE_LANES", 4)),
                   help="parallel fix attempts (default 4)")
    p.add_argument("--models", default=os.environ.get("PATCHRACE_MODELS", "auto"),
                   help='comma-separated model ids, given to lanes in turn (default "auto" = Nexus Auto)')
    p.add_argument("--rounds", type=int, default=3, help="attempts per lane, with test feedback (default 3)")
    p.add_argument("--max-tokens", type=int, default=8192)
    p.add_argument("--timeout", type=float, default=90.0, help="seconds allowed for one test run")
    p.add_argument("--mock", action="store_true", help="no API calls: replay canned answers (demo only)")


def config_from(args, apply=False) -> RaceConfig:
    return RaceConfig(
        repo=args.repo, test_command=args.test_command, lanes=max(1, args.lanes),
        models=[m.strip() for m in args.models.split(",") if m.strip()] or ["auto"],
        rounds=max(1, args.rounds), max_tokens=args.max_tokens, test_timeout=args.timeout, apply=apply,
    )


def cmd_run(args) -> int:
    try:
        client = make_client(args)
    except LLMError as e:
        print(f"{RED}{e}{RESET}", file=sys.stderr)
        return 2
    width = {"n": 0}

    def printer(ev):
        kind = ev["type"]
        t = f"{DIM}{ev['t']:6.2f}s{RESET}"
        if kind == "race_start":
            print(f"{BOLD}Patch Race{RESET} on {ev['repo']}  ·  {ev['lanes']} lanes  ·  {ev['provider']}")
        elif kind == "baseline":
            if ev["passed"]:
                print(f"{t} {GREEN}tests already pass, nothing to fix{RESET}")
            else:
                print(f"{t} {RED}tests fail{RESET} ({ev['seconds']}s). Racing for a fix...")
        elif kind == "lane_answer":
            est = "~" if ev["estimated"] else ""
            print(f"{t} lane {ev['lane']} answered round {ev['round']}: {est}{ev['tokens']} tokens, "
                  f"{est}{ev['tps']} tok/s, first token {ev['first_token_s']}s"
                  + (f", served by {ev['served_by']}" if ev["served_by"] else ""))
        elif kind == "lane_status":
            st = ev["status"]
            if st == "red":
                print(f"{t} lane {ev['lane']} {RED}still red{RESET} after round {ev['round']}, retrying with the new failure")
            elif st == "rejected":
                print(f"{t} lane {ev['lane']} {RED}rejected{RESET}: {ev['note']}")
            elif st in ("failed", "error"):
                print(f"{t} lane {ev['lane']} {RED}{st}{RESET}: {ev.get('note', '')}")
            elif st == "testing":
                print(f"{t} lane {ev['lane']} running tests on {', '.join(ev['files'])}")
        elif kind == "winner":
            print(f"\n{t} {GREEN}{BOLD}GREEN{RESET} lane {ev['lane']} ({ev['strategy']}, round {ev['round']}) "
                  f"in {ev['seconds']}s\n")
            print(ev["diff"])
        elif kind == "applied":
            print(f"{GREEN}Applied to {', '.join(ev['files'])}{RESET}")
        elif kind == "race_end":
            if not ev["already_green"]:
                est = " (estimated)" if ev["tokens_estimated"] else ""
                print(f"{BOLD}Done{RESET} in {ev['wall_seconds']}s. Time to green: {ev['time_to_green']}s. "
                      f"Same attempts one after another: {ev['sequential_seconds']}s. "
                      f"Tokens out{est}: {ev['completion_tokens']}.")
                if ev["served_by"]:
                    print(f"Models that answered: {', '.join(ev['served_by'])}")
                if "report_path" in ev:
                    print(f"{DIM}Report: {ev['report_path']}{RESET}")

    try:
        report = Race(config_from(args, apply=args.apply), client, printer).run()
    except LLMError as e:
        print(f"{RED}{e}{RESET}", file=sys.stderr)
        return 2
    s = report["summary"]
    if s["fixed"] and not args.apply:
        print(f"\nRe-run with --apply to write the fix into {os.path.abspath(args.repo)}")
    return 0 if (s["fixed"] or s["already_green"]) else 1


def cmd_check(args) -> int:
    try:
        client = FireworksClient(os.environ.get("FIREWORKS_API_KEY", ""))
        comp = client.stream([{"role": "user", "content": "Reply with the single word: pong"}],
                             args.model, 0.0, 512, lambda *a: None, lambda: False)
    except LLMError as e:
        print(f"{RED}{e}{RESET}")
        return 2
    print(f"{GREEN}OK{RESET}  answer={comp.text.strip()[:40]!r}  served_by={comp.served_by or '?'}  "
          f"first_token={comp.first_token_s:.2f}s  total={comp.seconds:.2f}s")
    return 0


def main(argv=None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="patchrace", description="Race open models to a verified fix.")
    parser.add_argument("--version", action="version", version=f"patch-race {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="race to a fix in the terminal")
    add_race_args(p_run)
    p_run.add_argument("--apply", action="store_true", help="write the winning fix into the project")
    p_run.set_defaults(func=cmd_run)

    p_serve = sub.add_parser("serve", help="open the race view in your browser")
    add_race_args(p_serve)
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--no-browser", action="store_true")
    p_serve.set_defaults(func=lambda a: __import__("patchrace.server", fromlist=["serve"]).serve(a))

    p_check = sub.add_parser("check", help="check that your Fireworks key works")
    p_check.add_argument("--model", default=os.environ.get("PATCHRACE_MODELS", "auto").split(",")[0])
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)
