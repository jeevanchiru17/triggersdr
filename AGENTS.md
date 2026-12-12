# AGENT.md — Instructions for the coding agent

You are helping Jeevan build **TriggerSDR** during a 3-hour build sprint (Airtribe "Ship Your First GTM Agent", Bengaluru, Sat 12 Dec 2026, 11 AM–3 PM). The full spec is in `TriggerSDR_BUILD_SPEC.md`. Read it before writing code. Background context is in `memory.md`.

## ⚠️ OVERRIDE — official challenge rules (read first, these beat the spec)

- **Deadline 1:30 PM.** Build window is 11:30–1:30 (2 hours, not 3). Then a 5-minute live demo on a fresh input. Jury + audience score.
- **A live public URL is required.** Deploy early (by ~1:00 PM): push to GitHub → **Streamlit Community Cloud** (share.streamlit.io), API keys in Streamlit Secrets. Redeploy as you go.
- **Our problem statement:** Prospecting → "Funding and hiring signal alerts" + Outbound → "Personalised first-line and email writer".
- **Must have:** real input (any real company typed live, not a hard-coded example), ends in an action, human approves before anything reaches a customer. Draft only; never send to real prospects.
- **Cut for time:** FastAPI, n8n daily scan, Verifier retry loop, scan mode. n8n on localhost can't be reached from the deployed app. Use a **Slack incoming webhook called directly from Streamlit** for the alert, plus a **mock CRM table** (CSV / `st.session_state` shown in the app) that gets a row on Approve. Use n8n only if a teammate has n8n Cloud running in under 10 minutes.
- **Keep:** Scout → Researcher → Scorer (skip cold) → Writer → Verifier as a LangGraph graph, live trace in the UI, Approve button.
- **Label the UI trace with the judges' 4 steps:** "01 Spots a trigger" (Scout), "02 Does the research" (Researcher), "03 Decides and writes" (Scorer, Writer, Verifier), "04 Takes the action" (Approve → CRM row + Slack).
- **Mock CRM:** `cache/crm.csv` with columns date, company, signal, score, tier, confidence, status. Show it with `st.dataframe` under the results so the judges see the row appear on Approve.
- **Streamlit Cloud deploy:** `requirements.txt` at repo root, `app.py` as the entry file, secrets in `.streamlit/secrets.toml` locally (gitignored) and read with `st.secrets` falling back to `os.getenv`.

### Revised timeline (from 12:15)
| Time | Step |
|---|---|
| 12:15–12:40 | Tools + Scout/Researcher/Scorer nodes, run in terminal on 1 company |
| 12:40–1:00 | Writer + Verifier nodes, wire graph |
| 1:00–1:15 | Streamlit UI + Approve (Slack webhook + mock CRM row). Push to GitHub, deploy to Streamlit Cloud |
| 1:15–1:25 | Test on the live URL with 3 real companies; cache results as fallback |
| 1:25–1:30 | Post on LinkedIn/X with the live link; rehearse demo |

### LangChain GTM-agent rules kept today (cheap versions)
- Human in the loop: Approve is the only path to Slack/CRM; nothing is emailed.
- Contact-history check first: if the company is already in `cache/crm.csv`, warn "already contacted" before running.
- Explainability: show the fit reasons and which sources each email claim used.
- Edit memory, follow-ups and the eval suite are **next steps**, not today.

## Mission

Ship a **working, demoable** signal-to-meeting GTM agent by ~2:45 PM. A working demo matters more than extra features, clean architecture or tests.

## How to work

- Follow the build order in spec section 10. Finish each step and make it run before starting the next.
- After every step, give a one-line status and the exact command to run it.
- Prefer the simplest thing that works. Build the LangGraph graph as a straight line first, make it run, then add the conditional edge (skip cold leads) and the Verifier → Writer retry loop.
- LangGraph nodes return only the state keys they change. Use `.with_structured_output()` for every LLM call.
- n8n is for automation only (triggers, Slack, Gmail, Sheets). Keep all reasoning in LangGraph. Export n8n workflows as JSON into `n8n/`.
- If n8n OAuth (Slack/Gmail/Sheets) takes more than ~10 minutes, switch to a plain Slack incoming-webhook HTTP node and skip Gmail.
- Use Pydantic models from `schemas.py` for every agent input and output. Agents refer to evidence by `source_id` only.
- Wrap every external API call (Gemini, Tavily, Firecrawl, Slack) in try/except. On failure, fall back to `cache/<slug>.json` and show the error in the UI trace instead of crashing.
- Cache every successful run to `cache/`. `USE_CACHE=true` must let the whole app run offline.
- Keep secrets in `.env`. Never hard-code keys or print them in logs.
- Ask before adding a new dependency that isn't in the spec.

## Hard rules

- **Never cut the Verifier agent.** It's the main differentiator.
- **No auto-sending emails.** Draft + human approval only.
- **No LinkedIn scraping.** Use company sites, news, job boards and Tavily search.
- No auth, database, or multi-user features.
- Don't invent facts in prompts or sample data; demo data must come from real sources.

## If time is running out, cut in this order

1. n8n daily scan workflow
2. Gmail + Sheets nodes in n8n (keep Slack only)
3. Verifier → Writer retry loop (keep the Verifier itself)
4. Scan mode (keep single-company mode)
5. Firecrawl (use Tavily snippets only)
6. Detailed scorer rubric (use a simpler score with reasons)

## Stack

- **LangGraph** (`StateGraph`) — agent pipeline: scout → researcher → scorer → (skip if cold) → writer → verifier → (retry writer if confidence < 60, max 2 attempts)
- **Gemini Flash** via `langchain-google-genai`
- **Tavily** search, **Firecrawl** scraping (bs4 fallback)
- **Pydantic v2** schemas, **python-dotenv**
- **FastAPI** — `/run`, `/scan`, `/health` for n8n to call
- **n8n** — Approve workflow (Webhook → Slack → Gmail draft → Sheets) and optional daily scan (Schedule → `/scan` → `/run` → Slack digest)
- **Streamlit** — demo UI with live `graph.stream()` trace

## Definition of done

- Typing a company name returns a full result (signal, brief, fit score, draft, verified draft) in under ~90 seconds
- Every kept email claim links to a real source URL
- The Verifier visibly removes at least one unsupported claim in a test case
- Cold leads stop at the scorer; Approve triggers n8n and a Slack message appears
- The app runs with `USE_CACHE=true` and no network
- 5 recently funded companies pre-cached for the demo

## Run

```
pip install -r requirements.txt
npx n8n                              # terminal 1 → http://localhost:5678
uvicorn api:app --port 8000 --reload # terminal 2
streamlit run app.py                 # terminal 3
```

If n8n runs in Docker, it reaches the API at `http://host.docker.internal:8000`.
