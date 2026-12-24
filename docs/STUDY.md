# The Patch Race study

Can free, open-weight coding models on one university GPU fix real bugs if several attempts race and the
tests pick the winner? This folder of scripts measures that over many bugs instead of one demo.

## Bug sets

| Set | Bugs | Where |
|---|---|---|
| QuixBugs (Python) | 39 | `bench/quixbugs/`, built by `scripts/make_quixbugs.py` |
| Real open-source bugs | coming | |
| Region-specific bugs (Indian conventions and their Western twins) | coming | |

QuixBugs is by James Koppel and others, MIT licensed (`bench/quixbugs/LICENSE-QuixBugs`). Each program
is its own small project with the buggy file and a stdlib `unittest` test, checked to fail on the buggy
program and pass on the correct one. `detect_cycle` is left out because the correct program fails its
converted test.

## Running it on a Slurm GPU

```bash
OLLAMA_DIR=/path/to/ollama sbatch scripts/study.sbatch
```

One job starts Ollama on the GPU node, downloads the model if needed, races every bug and appends one
JSON line per race to `results/study.jsonl`. No laptop or ssh tunnel is involved. If the 4-hour limit
stops it, submit it again: finished races are skipped. Settings come from the environment:

| Variable | Default | Meaning |
|---|---|---|
| `MODELS` | `qwen2.5-coder:7b` | comma-separated; each model races every bug on its own |
| `LANES` | `1,4` | lane counts to compare |
| `ROUNDS` | `6` | attempts per lane |
| `BUGS` | `bench/quixbugs/bugs.json` | comma-separated bug lists |
| `OUT` | `results/study.jsonl` | results file |

The table of results, at any time:

```bash
python3 scripts/study.py --summary --out results/study.jsonl
```

Without a GPU, `python3 scripts/study.py --mock --limit 3` checks the pipeline with canned answers.

## What each result line holds

Bug, model, lane count, fixed or not, time to green, wall time, the same attempts' back-to-back time,
tokens, the winning lane, round and diff, and for every lane a rough failure label per round: repeated
answer, unusable answer, tried to edit tests, broken code, timeout or wrong logic.
