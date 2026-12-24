# Patch Race

**Red test in, verified fix out.** Patch Race gives one failing test suite to several model "lanes"
at the same time. Each lane proposes a fix, the fix is applied in its own sandbox copy of the project,
your real tests run on it, and the first fix your tests prove wins.

It runs **free and offline by default** on local models through [Ollama](https://ollama.com).
Gemini, Fireworks AI or any OpenAI-compatible server can be added as extra lanes, and local and cloud
lanes can race each other.

![Patch Race fixing demo/quick_cart in 19.66 s with a local 7B model](docs/race-view.png)

## Why

A red test blocks a merge. The fix is often small, but getting there means reading the traceback,
guessing, re-running the suite and guessing again. Coding assistants give you a *suggestion* that you
still have to check. Patch Race changes the output to *a patch that has already passed your tests*:

- **Several approaches at once.** Each lane takes a different approach (smallest change, root cause,
  edge cases, clean rewrite), so one wrong guess doesn't cost a whole round trip.
- **Your tests decide.** Nothing counts as fixed until your own test command passes in a sandbox copy.
  Your project isn't touched unless you press Apply (or pass `--apply`).
- **It can't cheat.** Edits to test files (`test_*.py`, `tests/`, `*.test.ts`, `conftest.py` …) are
  rejected, and so are edits that point outside the project or quote code that isn't in the file.
- **It learns from failure.** A lane whose fix is still red gets the new failure output, is told whether
  it made progress, and tries again with more variety, up to `--rounds` times. An attempt that repeats an
  earlier one, or changes nothing, is caught before the tests run again.
- **No lock-in, no bill.** Small local coder models are often enough for focused bugs, and racing
  several attempts makes up for any one of them being wrong.

## How it works

```
your tests ──► run once in a sandbox ──► failure output + source files
                                              │
           ┌──────────────┬───────────────────┼───────────────┐
         lane 1         lane 2             lane 3          lane 4      (parallel, streamed)
        Surgeon       Root cause         Edge cases        Rewrite
           │              │                   │               │
   SEARCH/REPLACE edits → applied in a fresh sandbox copy → your test command
           │ red? feed the new failure back and try again (up to --rounds)
           ▼
   first lane whose tests pass wins → diff → Apply
```

- **Models:** every provider is reached through the OpenAI chat-completions protocol with streaming,
  so the race view shows tokens per second and the model that served each lane.
- **Answer format:** for small projects (under about 12,000 characters of source) models send back
  whole files, which small local models get right far more often. For bigger projects they send
  SEARCH/REPLACE blocks, and a block whose SEARCH text isn't in the file is rejected. `--format` overrides.
- **Bounded prompts:** each retry carries only the original task, the last attempt and its new failure, so
  the prompt never outgrows a small model's context window. Every failing assertion is listed at the
  top of the prompt, so a model sees all the expectations it has to meet, not only the first.
- **Sandbox:** each attempt runs in a fresh temporary copy of the project (without `.git`,
  `node_modules` or virtualenvs), with a timeout on the tests (`--timeout`, default 90 s).
- **No dependencies:** standard-library Python only. The web view is one HTML file served locally.

## Quick start (free, on your laptop)

Needs Python 3.9+ and [Ollama](https://ollama.com/download).

```bash
ollama pull qwen2.5-coder:7b          # about 4.7 GB; use qwen2.5-coder:3b on an 8 GB machine
git clone https://github.com/PujaSridhar/patch-race && cd patch-race
python3 -m patchrace check            # one tiny prompt to each model: prints latency
python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest"
```

The last command opens the race view in your browser. Press **Start race**.

**Recommended for real results: a GPU.** A 7B model on a laptop writes about 15-20 tokens a second, so
one race takes several minutes, and small models miss more fixes. If you can use a GPU server (a
university lab, a cloud GPU), run a bigger model there and tunnel to it; see
[docs/GPU_SERVER.md](docs/GPU_SERVER.md). The laptop setup is best for trying Patch Race out.

**When a race finds no fix,** see exactly what each lane changed and which checks still failed:

```bash
python3 -m patchrace last --repo demo/inr_invoice
```

Terminal only, then write the fix into the project:

```bash
python3 -m patchrace run --repo demo/inr_invoice --test "python3 -m unittest"
python3 -m patchrace run --repo demo/inr_invoice --test "python3 -m unittest" --apply
```

On your own project, pass your own test command, for example
`--repo ~/code/myapp --test "python -m pytest -x tests/test_orders.py"` or `--test "npm test"`.
Patch Race runs that command on your machine, the same as running your tests yourself.

**No models at all?** Add `--mock` to replay canned answers on `demo/inr_invoice`. The view is labelled
"MOCK (no model calls)" and every number in it is simulated; it's there to show the sandbox, the race
view and the test-file guard.

### Choosing models

| Setup | Command |
|---|---|
| One local model (default) | `--models qwen2.5-coder:7b` |
| Two local models | `--models qwen2.5-coder:7b,qwen2.5-coder:3b` |
| Local vs Gemini free tier | `--models qwen2.5-coder:7b,gemini:gemini-2.5-flash` (needs `GEMINI_API_KEY`) |
| Gemini only | `--provider gemini` |
| Fireworks AI | `--provider fireworks --models glm-latest` (needs `FIREWORKS_API_KEY`) |
| LM Studio, vLLM, Groq, OpenRouter … | `--provider custom` with `PATCHRACE_BASE_URL` (and `PATCHRACE_API_KEY`) |

Models are given to lanes in turn. Keys and defaults can live in a `.env` file; see `.env.example`.
Cloud model names change over time, so check your provider's current list if one is refused.

**Local tips.** With only local models, Patch Race defaults to 2 lanes and 2,048 tokens per answer,
because a laptop runs lanes largely one after another. It asks Ollama for an 8,192-token context window
(`PATCHRACE_NUM_CTX` to change it) and stops with a clear message if a prompt would not fit, instead of
letting Ollama silently cut it. For real speed, run the model on a GPU server: see
[docs/GPU_SERVER.md](docs/GPU_SERVER.md).

### Options

| Flag | Default | Meaning |
|---|---|---|
| `--provider` | `ollama` | default provider: `ollama`, `gemini`, `fireworks`, `custom` |
| `--models` | provider default | comma-separated models, given to lanes in turn |
| `--lanes` | 2 local, 4 otherwise | parallel attempts |
| `--rounds` | 3 | attempts per lane, each with the latest test failure |
| `--timeout` | 90 | seconds allowed for one test run |
| `--max-tokens` | 2048 local, 8192 otherwise | per answer (thinking models need room) |
| `--format` | `auto` | `whole` files, `search`/replace blocks, or `auto` by project size |
| `--apply` | off | write the winning fix into the project (`run` only; the web view has a button) |

Every run writes a JSON report to `<project>/.patchrace/`: the baseline failure, each lane's tokens,
tokens per second, the models that served it, every round's answer, the change it made and the checks
that still failed, time to green and the winning diff. `python3 -m patchrace last` prints it.

## Demo projects

- `demo/quick_cart`: one bug, a discount that returns the discount instead of the discounted price.
  2 of 2 tests fail. The quickest way to see a laptop model go green.
- `demo/inr_invoice`: Indian rupee formatting for invoices. `format_inr` uses western 3-digit grouping
  (`₹100,000.00`) instead of lakh/crore grouping (`₹1,00,000.00`) and mangles negative amounts.
  4 of 7 tests fail.
- `demo/upi_split`: splitting a bill in paise and building UPI payment links. Four bugs across two
  files: float rounding in `to_paise`, leftover paise dropped, UPI IDs with dots rejected, amounts
  without two decimals. 5 of 5 tests fail. (Mock mode has no canned answers for this one.)

## Benchmark

```bash
python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5
python3 scripts/bench.py --repo demo/upi_split  --test "python3 -m unittest" --runs 5
python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5 --lanes 1
```

Each prints success rate, median and worst time to green, tokens and the models that answered, and
saves the runs to `bench-results.json`. The `--lanes 1` run is the one-attempt-at-a-time baseline.

### Results

| Setup | Demo | Result |
|---|---|---|
| qwen2.5-coder:7b on a Mac laptop (Ollama), 2 lanes | `quick_cart` | green in 19.7 s, round 1, 198 tokens |
| qwen2.5-coder:7b on a Mac laptop (Ollama), 2 lanes | `inr_invoice` | no fix in 3 rounds; the model repeated the same wrong answer, so this one needs a bigger model |
| qwen2.5-coder:14b on a university GPU (RTX A4500, Ollama), 4 lanes | `inr_invoice` | no fix in 3 rounds (207 s) or 6 rounds (199 s, model already loaded); about 23 tokens/s per lane. The 4 lanes together took 207 s against 821 s back to back. Lanes kept grouping every digit in twos (`₹10,03,00.00` for `₹1,00,300.00`) |

Single runs so far; `scripts/bench.py` gives success rates over several runs, and
[docs/STUDY.md](docs/STUDY.md) races whole bug sets (39 QuixBugs programs so far) in one GPU job. The rupee demo is the
hard one: Indian lakh/crore grouping trips up both local models so far.

## Limits

- It needs a test that reproduces the bug. No failing test, no race.
- Flaky tests can crown a wrong fix or hide a right one; run the suite twice before trusting a
  borderline result.
- Context is capped at about 60,000 characters of source, starting with files named in the failure.
  For big projects, pass a narrower test command so the traceback points at the right files.
- Small local models solve focused bugs far more often than design-level ones.
- The test-file guard goes by file names. A fix could still weaken behaviour the tests don't cover,
  so read the diff before Apply. That's why Apply is a separate step.
- Your test command runs locally with your permissions. Only race on code you trust.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

Covers edit parsing, whitespace-tolerant matching, the test-file and path guards, provider and model
parsing, clear failures for a missing key or a stopped Ollama, a full mock race (verified fix, project
untouched until Apply, a cheating lane rejected) and an already-green project.

## Author

Puja Sridhar, AI engineer in Bengaluru. Patch Race adds automated code repair to her work on agent
tracing, model fine-tuning and LLM agents.

MIT licensed.
