# Your steps, in order (about 2 hours including the video)

1. **Claim your Nexus Pass** with the email you registered with (link in the Dec 16 mail
   "Your Fireworks Ultra-fast Buildathon Nexus Pass is ready"). Install and sign in to the CLI:
   `curl -fsSL https://nexus.fireworks.ai/install.sh | bash` then `nexus login`.
2. **Create a Fireworks API key** (starts with `fw_`) in your Fireworks account. Keep it on your Mac only.
3. **Unzip patch-race**, then:
   ```bash
   cd patch-race
   cp .env.example .env        # paste your key after FIREWORKS_API_KEY=
   python3 -m patchrace check
   python3 -m unittest discover -s tests -t .
   python3 -m patchrace serve --repo demo/inr_invoice --test "python3 -m unittest"
   ```
   If `check` fails, send me the error text (never the key).
4. **Build part of it yourself through Nexus** so your usage note is true. Open-weight only:
   `nexus auto --providers fireworks`, then start your agent through Nexus (`nexus claude` for Claude Code,
   or OpenCode / Codex CLI). A useful task to give it:
   "Add demo/js_cart: a tiny Node.js shopping-cart module with a failing `node --test` suite (two real
   bugs), and a line about it in README's Demo projects section."
   Then race it: `python3 -m patchrace run --repo demo/js_cart --test "node --test"`.
5. **Benchmark** (fills the README's TODO_FILL rows):
   ```bash
   python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5
   python3 scripts/bench.py --repo demo/inr_invoice --test "python3 -m unittest" --runs 5 --lanes 1 --out bench-1lane.json
   ```
   Send me the printed JSON and I'll write the Results section.
6. **Screenshot** the race view after a green run → `docs/race-view.png`.
7. **Public GitHub repo** named patch-race, push, check `.env` is not in it (`.gitignore` covers it).
8. **Record the video** with docs/DEMO_SCRIPT.md.
9. **Nexus screenshots**: Analytics → Usage and Savings, account ID visible, email and keys hidden.
10. **Submit** at the buildathon dashboard with docs/SUBMISSION.md, before Mon 10:29 AM IST.
