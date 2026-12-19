# Demo video plan (aim for 4:00, hard stop at 5:00)

Record in your own voice (any language). No AI voiceover: it makes the entry ineligible.
Screen: browser with the race view on the left half, a terminal on the right. Close other tabs.

Before you press record:
- `python3 -m patchrace check` works.
- Run the race once on `demo/inr_invoice` to warm up, then reset the demo:
  `git checkout demo/inr_invoice/invoice.py` (or re-copy the folder) so the tests fail again.
- Open Nexus Analytics in another tab for the last segment.

## 0:00 – 0:30 · The problem
"I'm Puja, an AI engineer in Bengaluru. When a test goes red, the fix is often one line, but getting
there means reading the traceback, guessing, re-running, guessing again. Coding assistants give you a
suggestion you still have to check. I wanted the output to be a fix that has already passed my tests."

Show: terminal, `python3 -m unittest` in demo/inr_invoice: 4 failures, ₹100,000.00 instead of ₹1,00,000.00.

## 0:30 – 1:20 · The design and how Nexus fits
"Patch Race starts four lanes at once, each with a different approach: smallest change, root cause,
edge cases, rewrite. Every lane streams from Fireworks Nexus with model auto and no closed key, so Nexus
picks an open-weight model and Ultra-fast is on. Each answer is applied in its own sandbox copy and my
real test command decides. If it's still red, the lane gets the new failure and tries again. Edits to
test files are refused, so nobody wins by deleting the test."

Show: README diagram for five seconds. Mention which coding agent you used and what you did with
Nexus yourself (one sentence, true).

## 1:20 – 3:00 · Live run with a real input
Run: `python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest"`, press Start race.
Narrate what you see, don't read numbers you can't see:
- failing output on the left, timer running
- lanes streaming, tokens per second per lane, which model served each lane
- a lane going red or rejected, if it happens, and why
- the green lane, the timer stopping, the diff
Press **Apply fix to project**, then in the terminal run `python3 -m unittest` → OK.

Optional, if time allows: run it on `demo/upi_split` (four bugs in two files) or on a real failing test
from one of your own repos.

## 3:00 – 3:40 · Evidence
Show `bench-results.json` or the README Results table: success rate, median time to green, the
one-lane comparison. Then the Nexus Analytics tab: token usage and model names.

## 3:40 – 4:00 · Close
Say: "My favorite feature about Fireworks Nexus is …" with a real example from your build, e.g. Nexus
Auto telling me which open model served each lane while Ultra-fast kept every retry under a few seconds.
"Patch Race: red test in, verified fix out." Stop recording.
