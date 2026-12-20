# Recording a short demo (about 2 minutes)

Useful for a portfolio page, a LinkedIn post or a README GIF.

Before you record:
- `python3 -m patchrace check` works and the model is already loaded (run one race first, because the
  first request to a local model includes loading it into memory).
- Reset the demo so its tests fail again: `git checkout demo/inr_invoice`.
- Screen: the race view in the browser, a terminal next to it.

## 0:00 – 0:20 · The problem
Show `python3 -m unittest` in `demo/inr_invoice`: 4 failures, `₹100,000.00` where Indian formatting
expects `₹1,00,000.00`. "The fix is small, but finding it means reading, guessing and re-running."

## 0:20 – 0:45 · The idea
"Patch Race starts four lanes at once, each with a different approach. Each fix runs against my real
tests in its own sandbox, and the first one that passes wins. Edits to test files are refused. It runs
on free local models through Ollama."

## 0:45 – 1:40 · Live run
`python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest"`, press Start race.
Point out the lanes streaming, tokens per second, a lane going red and retrying, the green lane and the
diff. Press **Apply fix to project**, then run `python3 -m unittest` in the terminal: OK.

## 1:40 – 2:00 · Close
Mention the benchmark numbers from your own runs, and that the same command works on any project with a
test command. "Red test in, verified fix out."
