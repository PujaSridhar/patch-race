# Patch Race

**Red test in, verified fix out, in seconds.** Patch Race sends one failing test suite to several
open models on Fireworks Nexus at the same time, applies each proposed fix in its own sandbox, runs
your real tests on it, and hands back the first fix the tests prove. Built for the Fireworks
Ultra-fast Buildathon (Indie track, open-weight models only).

<!-- TODO: save a screenshot of the race view as docs/race-view.png, then replace this line with: ![race view](docs/race-view.png) -->

## Who it's for and why

A red test blocks a merge. For a developer, the fix is often small, but getting to it means
switching context, reading the traceback, trying something, re-running the suite and trying again.
Coding assistants help, but they hand you a *suggestion* that you still have to check.

Patch Race changes the unit of output from "a suggestion" to "a patch that already passed your
tests":

- **Several approaches at once.** Each lane takes a different approach (smallest change, root
  cause, edge cases, clean rewrite), so one wrong guess doesn't cost a whole round trip.
- **Your tests are the judge.** Nothing counts as fixed until your own test command passes in a
  sandbox copy of the project. Your project is not touched unless you press Apply (or pass `--apply`).
- **It can't cheat.** Edits to test files (`test_*.py`, `tests/`, `*.test.ts`, `conftest.py` …)
  are rejected, and so are edits that point outside the project.
- **Speed is the feature.** Retrying with the new failure output is only worth it when each
  attempt takes seconds. Fireworks' ultra-fast open-model inference makes the loop
  *write → test → read failure → rewrite* fast enough to watch live.

### What it saves (with the assumptions spelled out)

| | Number | Source |
|---|---|---|
| Median time to green on `demo/inr_invoice` (4 lanes) | **TODO_FILL s** | `scripts/bench.py`, 5 runs, see Results |
| Same attempts run one after another | **TODO_FILL s** | same runs (`sequential_seconds`) |
| Success rate | **TODO_FILL / 5** | same runs |

Assumption for the team-level estimate: a team that hits 10 red builds a week, where each one
costs a developer about 15 minutes of context switching, loses 2.5 hours a week. Patch Race won't
fix every failure, so the honest claim is "the share of those 15-minute detours that become a
one-click Apply", which is the success rate above on bugs like these.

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

- **Model calls:** Fireworks' OpenAI-compatible endpoint (`https://api.fireworks.ai/inference/v1`),
  streaming, model `auto` (Nexus Auto). With no Anthropic or OpenAI key connected, Nexus Auto only
  uses Fireworks open-weight models, and Fireworks turns on Ultra-fast for eligible open-weight
  calls. The `model` field of every response names the model that actually served the turn;
  Patch Race shows it on each lane and in the report.
- **Pin models instead:** `--models glm-latest,auto` hands lanes models in turn.
- **Edit format:** models answer with SEARCH/REPLACE blocks. A block whose SEARCH text isn't in the
  file is rejected, so a model can't "fix" code it never read.
- **Sandbox:** every attempt runs in a fresh temporary copy of the project (without `.git`,
  `node_modules`, virtualenvs). Tests have a timeout (`--timeout`, default 90 s).
- **No dependencies:** standard-library Python only. The web view is one HTML file served locally.

## Run it

Needs Python 3.9+. Nothing to install.

```bash
git clone https://github.com/PujaSridhar/patch-race && cd patch-race
cp .env.example .env            # then paste your Fireworks key into .env
python3 -m patchrace check      # one tiny call: prints the model that answered and the latency
```

Race in the browser (the demo view):

```bash
python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest"
```

Race in the terminal, then write the fix into the project:

```bash
python3 -m patchrace run --repo demo/inr_invoice --test "python3 -m unittest"
python3 -m patchrace run --repo demo/inr_invoice --test "python3 -m unittest" --apply
```

On your own project, pass your own test command, for example
`--repo ~/code/myapp --test "python -m pytest -x tests/test_orders.py"` or `--test "npm test"`.
Patch Race runs that command on your machine, the same as running your tests yourself.

**No key?** Add `--mock` to replay canned answers on `demo/inr_invoice`. The UI labels this mode
"MOCK (no model calls)" and every token count as an estimate. Mock mode exists so judges can see
the sandbox, the race view and the test-file guard without an account; the results below come from
real Fireworks runs.

### Options

| Flag | Default | Meaning |
|---|---|---|
| `--lanes` | 4 | parallel attempts |
| `--rounds` | 3 | attempts per lane, each with the latest test failure |
| `--models` | `auto` | comma-separated model ids, given to lanes in turn |
| `--timeout` | 90 | seconds allowed for one test run |
| `--max-tokens` | 8192 | per answer (thinking models need room) |
| `--apply` | off | write the winning fix into the project (`run` only; the web view has a button) |

Every run writes a JSON report to `<project>/.patchrace/`: baseline failure, each lane's tokens,
tokens per second, models that served it, time to green and the winning diff.

## Demo projects

- `demo/inr_invoice` — Indian rupee formatting for invoices. `format_inr` uses western 3-digit
  grouping (`₹100,000.00`) instead of lakh/crore grouping (`₹1,00,000.00`) and mangles negative
  amounts. 4 of 7 tests fail.
- `demo/upi_split` — splitting a bill in paise and building UPI payment links. Four bugs across two
  files: float rounding in `to_paise`, leftover paise dropped, UPI IDs with dots rejected, amounts
  without two decimals. 5 of 5 tests fail. (Mock mode has no canned answers for this one.)

## Results

Reproduce with your own key:

```bash
python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5
python3 scripts/bench.py --repo demo/upi_split  --test "python3 -m unittest" --runs 5
python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5 --lanes 1
```

TODO_FILL: paste the JSON summaries here (success rate, median and worst time to green, tokens,
models that served).

## Limits

- It needs a test that reproduces the bug. No failing test, no race.
- Flaky tests can crown a wrong fix or hide a right one; run the suite twice before trusting a
  borderline result.
- Context is capped at about 60,000 characters of source, starting with files named in the failure.
  Very large projects should pass a narrower test command so the traceback points at the right files.
- The test-file guard goes by file names. A fix could still weaken behaviour the tests don't cover,
  so read the diff before Apply. That's why Apply is a separate step.
- Your test command runs locally with your permissions, the same as running it yourself. Only race
  on code you trust.

## Tests

```bash
python3 -m unittest discover -s tests -t .
```

Covers edit parsing, whitespace-tolerant matching, the test-file and path guards, a full mock race
(verified fix, project untouched until apply, a cheating lane rejected), and an already-green project.

## Built with

- **Fireworks Nexus** (Nexus Auto, open-weight models, Ultra-fast) for every model call at runtime.
- Coding agents: TODO_FILL (see SUBMISSION.md).
- Python standard library; no paid APIs besides Fireworks.

## Author

Puja Sridhar, AI engineer in Bengaluru. Patch Race adds automated code repair to her work on agent
tracing (Agent Black Box), model fine-tuning and LLM agents.

MIT licensed.
