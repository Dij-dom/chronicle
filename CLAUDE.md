# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Chronicle is a hackathon MVP (Google DeepMind Bangalore Hackathon) built around one hypothesis: an AI that builds a real model of a person's goals and decision history can give grounded, personalized career advice instead of generic advice. See [idea.md](idea.md) for the full pitch/vision and [hackathon_details.txt](hackathon_details.txt) for the event rules, judging criteria, and banned project types (note: "Basic RAG Applications" and "dashboard as main feature" are explicitly disqualifying — the multi-agent pipeline with visible hand-offs exists specifically to stay clear of that line).

The scoped MVP is a single domain: a career-decision assistant reasoning over one seed persona's decision history.

## Running it

Backend (FastAPI, also serves the frontend as static files):

```bash
cd app/backend
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Then open `http://localhost:8000/` — `main.py` mounts `../frontend` at `/`, so there is no separate frontend dev server or build step.

There are no tests, linter, or build tooling configured in this repo yet.

## Architecture

Three-file backend, no database — everything is in-memory/synthetic:

- **[seed_data.py](app/backend/seed_data.py)** — hardcoded persona (`PERSONA`) and their 7-decision career history (`DECISIONS`), each with situation/choice/reasoning/outcome/reflection. This is fabricated data standing in for what would normally be ingested from a resume, calendar, notes, etc. `get_persona_context()` is the single accessor used everywhere.

- **[agents.py](app/backend/agents.py)** — the core pipeline. Four agents run in sequence, each built as a distinct system prompt + LLM call, with each stage's output fed into the next stage's prompt (`prior_outputs`):
  1. `pattern` — mines decision history for recurring behavioral patterns
  2. `goal_alignment` — scores dilemma options against stated goals
  3. `devils_advocate` — explicitly argues against the emerging consensus
  4. `synthesis` — produces the final grounded recommendation, citing decision IDs
  
  `run_pipeline()` is a generator that yields each agent's step dict as it completes (not all at once) — this is what makes the hand-offs visible in the demo rather than a single retrieve+generate call. Every agent response is expected to cite specific decision IDs (`d1`..`d7`) as evidence; the final step extracts which IDs were actually cited for the frontend's citation pills.

- **[llm_provider.py](app/backend/llm_provider.py)** — pluggable provider behind a single `generate(system_prompt, user_prompt) -> str` interface, selected via `LLM_PROVIDER` env var (`mock` default, `gemini` for real calls):
  - `MockProvider` — no API key needed. Infers which agent role is calling (by keyword-matching the first sentence of the system prompt) and returns persona-aware canned-but-varied text referencing specific decision IDs, so the pipeline demos convincingly without live API access.
  - `GeminiProvider` — thin wrapper around `google-genai`, reads `GEMINI_API_KEY` from env, model defaults to `gemini-2.5-flash`. Swapping `LLM_PROVIDER=gemini` is meant to require zero other code changes since both providers share the same interface.

- **[main.py](app/backend/main.py)** — two endpoints: `GET /api/persona` (returns seed context) and `POST /api/decide/stream` (SSE stream of pipeline steps, one `data:` event per agent plus a final `event: done`). Note the deliberate `time.sleep(0.6)` between yields in `event_gen()` — pacing so the agent hand-off is visibly sequential in a live demo, not a real processing delay.

Frontend ([app/frontend/](app/frontend/)) is plain HTML/CSS/vanilla JS, no framework, no build step:
- **[app.js](app/frontend/app.js)** reads the SSE stream by hand (splitting on `\n\n`, parsing `data:` lines) and appends an `.agent-card` per step as it arrives, then reveals the `.final` card with citation pills once the `final` step lands.
- Several buttons (mic input, TTS, image viz, translate) are present but `disabled` — placeholders wired for hackathon-day integrations (Gemini Flash Live, TTS, Nano Banana 2 Lite, Live Translate) that aren't implemented yet in this rehearsal build.

## Working in this repo

- When extending the pipeline (new agent stage, new persona field, etc.), changes typically need to touch three places in lockstep: `SYSTEM_PROMPTS`/`PIPELINE` in `agents.py`, the corresponding branch in `MockProvider` in `llm_provider.py`, and `seed_data.py` if new fields are needed — the mock provider does not gracefully no-op on unrecognized roles.
- Keep `MockProvider` and `GeminiProvider` behaviorally interchangeable (same interface, same expectation that output cites decision IDs) so switching `LLM_PROVIDER` requires no downstream changes.
- The frontend has no module bundler — new JS/CSS just needs a `<script>`/`<link>` tag in `index.html`.
