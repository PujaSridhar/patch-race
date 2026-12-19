# Submission text (copy into the buildathon dashboard)

Deadline: Sun Dec 20, 8:59 PM PST = Mon Dec 21, 04:59 UTC = **Mon Dec 21, 10:29 AM IST**.

## Project name
Patch Race

## Description (180 characters max)
For developers blocked by a red test: Patch Race races open models on Fireworks Nexus in parallel, runs your real tests on each fix and returns the first one that passes.

(170 characters)

## Track and model category
- Track: **Indie**
- Model category: **Open-weight only**

## Public GitHub repository
https://github.com/PujaSridhar/patch-race

## Technologies used
- Fireworks Nexus API (Nexus Auto, open-weight models only, Ultra-fast) for every model call in the app
- Python 3 standard library (no other runtime dependencies), HTML/JS web view with Server-Sent Events
- Coding agents: TODO — name every agent you used, honestly. For example: "Claude Code (Anthropic) wrote the
  first version; I extended it with [your agent] running through Fireworks Nexus (open models)."
- Paid APIs: Fireworks only

## Nexus usage explanation (per builder)
TODO — write this in your own words and only about what you actually did. A true version could read:

"Patch Race's runtime is built on Nexus: every lane streams from the Fireworks API with model `auto`
and no closed-model key, so Nexus Auto routes each attempt to an open-weight model with Ultra-fast on,
and the app shows which model served each turn. I also used [agent] through Nexus to [the change you made,
e.g. add the JavaScript demo project]. My benchmark runs and the demo in the video are all Nexus calls,
which is the usage shown in my Analytics screenshots."

## Screenshots (per builder)
1. Nexus Analytics → Usage: dates, total tokens, model names for build week. Account ID visible.
2. Nexus Savings: last 7 days of savings and spend. Account ID visible.
Hide API keys, email address and billing details.

## Social profiles
LinkedIn, X, Discord — mark any you don't have.
