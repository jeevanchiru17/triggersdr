# TASKS.md — Build checklist

> **Superseded for today (12:49):** `AGENTS.md` OVERRIDE + `TriggerSDR_BUILD_SPEC.md` are the source of truth. Deadline 1:30 PM, Streamlit Cloud, Slack webhook + mock CRM CSV. Items here not in the override are next steps.


Work top to bottom. Each task should run before you tick it. Clock times are targets for Sat 12 Dec 2026.
Architecture and schemas: `PLAN.md`. Rules: `AGENTS.md`.

## Phase 0 — Setup (target 12:15)

- [ ] `uv init` + `pyproject.toml` with Python 3.12 and the dependencies from PLAN.md §5; `uv sync` succeeds
- [ ] Get a Gemini API key from AI Studio; get Tavily and Firecrawl keys
- [ ] `.env.example` (empty values) + `.env` (real keys) + `.gitignore` (`.env`, `.venv/`, `__pycache__/`)
- [ ] Create the folder skeleton from PLAN.md §2, with empty `memory/*.json` (`[]`) and `data/customers.json` (`[]`)
- [ ] `config.py` loads the env vars; check that it prints `GEMINI_MODEL` and `USE_CACHE` without printing any keys
- [ ] Fill in `data/icp.json` with the seller product + ICP (open question in PRD §7: decide now)

## Phase 1 — Contracts and evals first (target 12:35)

- [ ] `schemas.py` with every model from PLAN.md §3
- [ ] `state.py` with `GraphState`
- [ ] `evals/scenarios.json` with these scenarios:
  - [ ] fresh cold lead: full run, draft produced
  - [ ] already contacted within 14 days: stops at `do_not_send`
  - [ ] existing customer: stops (or uses the customer playbook with override)
  - [ ] no fresh signal: stops at `signal_scout`, no draft
  - [ ] draft with an unsupported claim (labelled fixture): the Verifier removes it
- [ ] `evals/run_evals.py` skeleton with the rule-based checks (node order, every kept fact cited, word count < 120 for cold, stops where expected)

## Phase 2 — Plumbing (target 12:55)

- [ ] `store.py` + `cache.py` (`slugify`, `get`, `put`)
- [ ] `trace.py` `@traced` decorator (timing, status, error note)
- [ ] `llm.py` `structured_call()`; test it on a toy schema
- [ ] `tools/search.py` (Tavily) returning `list[Source]` with IDs S1, S2…
- [ ] `tools/scrape.py` (Firecrawl, falling back to bs4)

## Phase 3 — Nodes and graph (target 1:45)

- [ ] `do_not_send` (log + customers; sets `relationship`)
- [ ] `signal_scout` (funding / hiring / launch in the last FRESH_DAYS)
- [ ] `researcher` (cited `CompanyBrief`)
- [ ] `icp_scorer` (score + reasons against `icp.json`)
- [ ] `playbooks.py` + `writer` (sentence-level output, reads `style.json`)
- [ ] **`verifier`** (code check + LLM check + rebuild)
- [ ] `rationale`
- [ ] `graph.py` wiring + the two early-exit routes; `run_company("X")` works from the CLI
- [ ] Cache every successful run; check that `USE_CACHE=true` works with WiFi off
- [ ] `uv run python -m evals.run_evals` passes

## Phase 4 — UI and human review (target 2:10)

- [ ] `app.py`: company input + Run; live agent trace (status, ms, errors)
- [ ] Results panel: signal, brief, fit score, rationale, each with source links
- [ ] Draft before vs after verification, with removed claims struck through and their reasons
- [ ] Send / Edit / Cancel buttons, plus "Run anyway" on a do-not-send block
- [ ] `actions.log_action` writes to `outreach_log.json` on every button
- [ ] Re-running the same company now stops at `do_not_send` (proves the loop works)

## Phase 5 — Learning loop and demo data (target 2:30)

- [ ] `actions.edit_memory` (diff → `StyleObservation` → `style.json`); the UI shows the applied notes on the next draft
- [ ] `actions.follow_ups` (2 drafts after Send, copy-only)
- [ ] Find 5 real, recently funded startups that match the ICP (via Tavily/news; record the source URLs)
- [ ] `scripts/precache.py` caches all 5; spot-check that every claim links to a real URL
- [ ] Optional: `tools/slack.py` posts the approved draft

## Phase 6 — Demo prep (target 2:45)

- [ ] Full offline run-through with `USE_CACHE=true`
- [ ] Reset `memory/` to a clean demo state (back up first)
- [ ] Record a 60-second backup video
- [ ] Rehearse: hook stat → persona → live run → trace → Verifier catch → edit-memory moment → evidence → business model → next steps

## If time runs out, cut in this order

Never cut: the human-in-the-loop flow, `do_not_send`, the Verifier.

1. LLM-judge evals (keep the rule-based ones)
2. Follow-up drafts
3. Slack post
4. Scan mode (PRD Flow C)
5. Firecrawl (Tavily snippets only)
6. Edit memory (keep logging Edit actions)
7. Detailed scorer rubric (simple score + reasons)
