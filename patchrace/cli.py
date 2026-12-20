"""Command line: `patchrace run`, `patchrace serve`, `patchrace check`."""
from __future__ import annotations

import argparse
import os
import sys
import time

from . import __version__
from .llm import PROVIDERS, LLMError, MockClient, Router, split_spec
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
    if getattr(args, "mock", False):
        return MockClient(answers=ANSWERS)
    return Router(args.provider)


def add_provider_args(p):
    p.add_argument("--provider", choices=list(PROVIDERS), default=os.environ.get("PATCHRACE_PROVIDER", "ollama"),
                   help="default provider for lanes (default: ollama, free local models)")
    p.add_argument("--models", default=os.environ.get("PATCHRACE_MODELS", ""),
                   help='comma-separated models given to lanes in turn; prefix one with a provider to mix, '
                        'e.g. "qwen2.5-coder:7b,gemini:gemini-2.5-flash" (default: the provider\'s default model)')


def add_race_args(p):
    p.add_argument("--repo", default=".", help="project folder to fix (default: current folder)")
    p.add_argument("--test", dest="test_command", required=True,
                   help='test command, e.g. "python -m pytest -x" or "npm test"')
    p.add_argument("--lanes", type=int, default=None,
                   help="parallel fix attempts (default 2 when every lane is a local Ollama model, else 4)")
    add_provider_args(p)
    p.add_argument("--rounds", type=int, default=3, help="attempts per lane, with test feedback (default 3)")
    p.add_argument("--max-tokens", type=int, default=None,
                   help="per answer (default 2048 for local Ollama models, else 8192)")
    p.add_argument("--format", dest="edit_format", choices=["auto", "whole", "search"], default="auto",
                   help="answer format: whole files (small projects) or search/replace blocks (default auto)")
    p.add_argument("--timeout", type=float, default=90.0, help="seconds allowed for one test run")
    p.add_argument("--mock", action="store_true", help="no API calls: replay canned answers (demo only)")


def all_local(args, models) -> bool:
    return all(split_spec(m, getattr(args, "provider", "ollama"))[0] == "ollama" for m in models)


def config_from(args, apply=False) -> RaceConfig:
    models = [m.strip() for m in args.models.split(",") if m.strip()] or [""]
    local = all_local(args, models) and not getattr(args, "mock", False)
    lanes = args.lanes or int(os.environ.get("PATCHRACE_LANES") or (2 if local else 4))
    max_tokens = args.max_tokens or (2048 if local else 8192)
    return RaceConfig(
        repo=args.repo, test_command=args.test_command, lanes=max(1, lanes), models=models,
        rounds=max(1, args.rounds), max_tokens=max_tokens, test_timeout=args.timeout, apply=apply,
        edit_format=getattr(args, "edit_format", "auto"),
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
        elif kind == "edit_format":
            print(f"{t} answer format: {'whole files' if ev['format'] == 'whole' else 'search/replace blocks'}")
        elif kind == "lane_answer":
            est = "~" if ev["estimated"] else ""
            print(f"{t} lane {ev['lane']} answered round {ev['round']}: {est}{ev['tokens']} tokens, "
                  f"{est}{ev['tps']} tok/s, first token {ev['first_token_s']}s"
                  + (f", served by {ev['served_by']}" if ev["served_by"] else ""))
        elif kind == "lane_status":
            st = ev["status"]
            if st == "red":
                last = [l for l in ev.get("output", "").splitlines() if l.strip()]
                why = next((l.strip() for l in reversed(last) if "Error" in l), last[-1].strip() if last else "")
                print(f"{t} lane {ev['lane']} {RED}still red{RESET} after round {ev['round']}: {why[:120]}")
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
                green = f"{ev['time_to_green']}s" if ev["fixed"] else "no passing fix"
                print(f"{BOLD}Done{RESET} in {ev['wall_seconds']}s. Time to green: {green}. "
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
    router = Router(args.provider)
    specs = [m.strip() for m in args.models.split(",") if m.strip()] or [""]
    worst = 0
    for spec in specs:
        provider, model = split_spec(spec, args.provider)
        name = f"{provider}:{model}"
        try:
            comp = router.stream([{"role": "user", "content": "Reply with the single word: pong"}],
                                 spec, 0.0, 512, lambda *a: None, lambda: False)
        except LLMError as e:
            print(f"{RED}FAIL{RESET} {name}: {e}")
            worst = 2
            continue
        print(f"{GREEN}OK{RESET}   {name}  answer={comp.text.strip()[:40]!r}  "
              f"first token {comp.first_token_s:.2f}s, total {comp.seconds:.2f}s")
    return worst


def main(argv=None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="patchrace", description="Race several models to a fix your own tests prove.")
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

    p_check = sub.add_parser("check", help="send one tiny prompt to each model to check the setup")
    add_provider_args(p_check)
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)
