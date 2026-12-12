# TriggerSDR — Build Spec

> Hand this file to your IDE agent (Claude Code / Copilot). Keep scope tight: working demo > features.

## ⚠️ Read first: today's real constraints (override anything below)

- **Deadline 1:30 PM** (build window 11:30–1:30). Then a 5-minute live demo on a fresh input.
- **Live public URL required** → deploy on **Streamlit Community Cloud** from GitHub; keys in Streamlit Secrets.
- **Skip for today:** FastAPI, n8n (localhost n8n can't be reached from the deployed app), Verifier retry loop, scan mode. Sections 8b and 8c are "next steps", not today's build.
- **Action step today:** on Approve, call a **Slack incoming webhook directly from Streamlit** and append a row to a **mock CRM table** (CSV + `st.dataframe`).
- **Problem statements covered:** Prospecting → "Funding and hiring signal alerts" + Outbound → "Personalised first-line and email writer".

## The 4 GTM-agent steps (how the judges frame it)

| Step | TriggerSDR |
|---|---|
| 01 Spots a trigger | Signal scout: fresh funding round / hiring spree for any company typed in |
| 02 Does the research | Researcher: website, careers page, news; every fact gets a source id |
| 03 Decides and writes | ICP scorer (cold leads stop) → Writer (90-word email) → Verifier (drops uncited claims) |
| 04 Takes the action | Human approves → mock CRM row + Slack alert. Email stays a draft. |

Show these four labels in the UI trace so the judges can map the demo to their framework.

## 1. What we're building

A **signal-to-meeting GTM agent**. It finds a fresh buying signal (a startup that just raised funding), researches the company, scores ICP fit, writes a short outreach email, and has a **Verifier agent check every claim against a source URL**. A human approves the draft before anything is sent.

**Pitch line:** "AI SDRs churned because they spammed and hallucinated. TriggerSDR only writes when there's a fresh signal, and only says what it can cite."

**Target user:** a founder or SDR at a Seed–Series B B2B SaaS company in India doing their own outbound.

**Default ICP (editable in config):** Indian B2B SaaS, Seed–Series B, raised in the last 30 days, hiring for sales/growth.

## 2. Non-goals (do NOT build)

- No auto-sending of emails. Draft + approve only.
- No LinkedIn scraping.
- No auth, no database, no multi-user. Local JSON cache is enough.
- No CRM sync (mention it as "next step" in the pitch).

## 3. Stack

- Python 3.11+
- **LangGraph** for the agent pipeline: a `StateGraph` with one node per agent, a conditional edge that skips cold leads, and a Verifier → Writer retry loop.
- **Gemini 2.x Flash** via `langchain-google-genai` (`ChatGoogleGenerativeAI`) and `GOOGLE_API_KEY`
- **Tavily** (`tavily-python`) for news/web search
- **Firecrawl** (`firecrawl-py`) for scraping company homepage/careers page (fallback: `httpx` + `beautifulsoup4`)
- **Pydantic** for every agent's input/output (`llm.with_structured_output(Model)`)
- **FastAPI** exposes the graph as HTTP endpoints so n8n (and the UI) can call it
- **Streamlit** for the demo UI
- **n8n** for automation around the agent: scheduled funding scans, and the approval flow (Slack message + Gmail draft + Google Sheets log)

### Who does what

| Layer | Tool | Job |
|---|---|---|
| Reasoning | LangGraph | Research, score, write, verify (the "brain") |
| API | FastAPI | `/run` and `/scan` endpoints |
| Automation | n8n | Triggers (schedule, webhook), Slack, Gmail, Sheets (the "hands") |
| Demo | Streamlit | Live trace + results for judges |

## 4. Environment

`.env`:
```
GOOGLE_API_KEY=
TAVILY_API_KEY=
FIRECRAWL_API_KEY=
N8N_APPROVE_WEBHOOK=http://localhost:5678/webhook/triggersdr-approve
USE_CACHE=true            # serve cached results if API fails
```

`requirements.txt`:
```
langgraph
langchain-core
langchain-google-genai
fastapi
uvicorn
tavily-python
firecrawl-py
pydantic>=2
streamlit
python-dotenv
httpx
beautifulsoup4
```

## 5. Project structure

```
triggersdr/
├── app.py                 # Streamlit UI
├── api.py                 # FastAPI: POST /run, POST /scan, GET /health
├── graph.py               # LangGraph StateGraph wiring the agents
├── schemas.py             # all Pydantic models + GraphState
├── config.py              # ICP definition, model name, limits
├── agents/
│   ├── signal_scout.py
│   ├── researcher.py
│   ├── scorer.py
│   ├── writer.py
│   └── verifier.py
├── tools/
│   ├── search.py          # Tavily wrapper
│   ├── scrape.py          # Firecrawl wrapper + bs4 fallback
│   └── n8n.py             # POST approved draft to the n8n webhook
├── n8n/
│   ├── approve_workflow.json
│   └── daily_scan_workflow.json
├── cache/                 # JSON per company (demo safety net)
├── .env
└── requirements.txt
```

## 6. Data contracts (`schemas.py`)

```python
from pydantic import BaseModel, HttpUrl
from typing import Literal

class Source(BaseModel):
    id: str              # "S1", "S2"...
    url: HttpUrl
    title: str
    snippet: str         # the exact text used as evidence

class Signal(BaseModel):
    company: str
    domain: str | None
    signal_type: Literal["funding", "hiring", "launch"]
    summary: str         # "Raised $5M Series A led by X"
    date: str | None
    source_ids: list[str]

class AccountBrief(BaseModel):
    company: str
    what_they_do: str
    stage_and_size: str
    recent_events: list[str]
    likely_pains: list[str]
    source_ids: list[str]

class FitScore(BaseModel):
    score: int           # 0–100
    tier: Literal["hot", "warm", "cold"]
    reasons: list[str]   # each reason short and specific

class EmailDraft(BaseModel):
    subject: str
    body: str            # <= 90 words, 2 specific personal points, 1 CTA

class Claim(BaseModel):
    text: str
    supported: bool
    source_id: str | None
    note: str | None

class Verification(BaseModel):
    claims: list[Claim]
    revised_body: str    # unsupported claims removed or softened
    confidence: int      # 0–100

class RunResult(BaseModel):
    signal: Signal
    sources: list[Source]
    brief: AccountBrief
    fit: FitScore
    draft: EmailDraft
    verification: Verification
    timings_ms: dict[str, int]
```

Keep a single shared `sources: list[Source]` registry for the run. Every agent refers to evidence by `source_id` only. This is what makes the Verifier possible.

## 7. Agents

Each agent is a LangGraph node: a function `(state: GraphState) -> dict` that returns only the keys it updates. All use `ChatGoogleGenerativeAI(model="gemini-2.0-flash")` with `.with_structured_output(<PydanticModel>)`. Temperature 0.2 except Writer (0.6).

### 7.1 Signal Scout
- **Input:** either a company name typed by the user, or "scan" mode.
- **Scan mode:** Tavily search queries like `"raised" seed OR "series a" India SaaS startup` with `days=30`, plus queries scoped to Inc42 / YourStory / Entrackr. Return top 5 candidate `Signal`s.
- **Single-company mode:** Tavily search `"<company> funding"` and `"<company> hiring"`, pick the freshest signal.
- Add every result used to the `sources` registry.

### 7.2 Researcher
- Scrape homepage + `/careers` (or `/jobs`) with Firecrawl. Truncate each page to ~4k chars.
- One more Tavily search for recent news.
- **Prompt:**
  > You are a B2B sales researcher. Using ONLY the sources provided (each has an id), write an AccountBrief. Every item must be traceable to a source id listed in `source_ids`. If something isn't in the sources, leave it out. Do not guess company size or revenue.

### 7.3 ICP Scorer
- Rubric in `config.py` (points add up to 100), e.g.:
  - Funded in last 30 days: 30
  - B2B SaaS: 20
  - Seed–Series B: 15
  - Hiring sales/growth roles: 20
  - India-based or India GTM: 15
- LLM fills each rubric line with evidence and points, then sum. `hot` ≥ 70, `warm` 40–69, `cold` < 40.
- **Prompt:**
  > Score this account against the rubric. For each rubric line give points and a one-line reason citing the brief. Never award points without evidence.

### 7.4 Writer
- **Prompt:**
  > Write a cold email from {sender_name} at {sender_company} ({sender_value_prop}) to the founder/head of growth at {company}.
  > Rules: max 90 words. Open with the specific signal (e.g., the funding round). Include exactly 2 specific, business-relevant details from the brief. One clear, low-friction CTA (15-min call). No flattery, no "I hope this finds you well", no made-up numbers. Plain text.
- Sender details come from a sidebar form in the UI (defaults in `config.py`).

### 7.5 Verifier (the differentiator — do not cut)
- **Input:** the draft body + full `sources` list with snippets.
- **Prompt:**
  > Split the email into atomic factual claims about the recipient company. For each claim, find a source snippet that directly supports it and return its id. If no snippet supports it, mark supported=false. Then produce revised_body: keep the email's tone and length, remove or soften every unsupported claim. Claims about the sender's own product don't need sources. Confidence = % of recipient claims supported.
- UI shows each claim green (supported, with clickable source) or red (removed).

## 8. LangGraph pipeline (`graph.py`)

### State

```python
from typing import TypedDict

class GraphState(TypedDict, total=False):
    company: str
    sources: list[Source]
    signal: Signal
    brief: AccountBrief
    fit: FitScore
    draft: EmailDraft
    verification: Verification
    writer_attempts: int
    timings_ms: dict[str, int]
    trace: list[str]          # human-readable step log for the UI
    errors: list[str]
```

### Graph

```
START → scout → researcher → scorer ─┬─(tier == "cold")──→ END   (no email for poor fits)
                                     └─(hot / warm)──→ writer → verifier ─┬─(confidence < 60 and writer_attempts < 2)──→ writer
                                                                          └─(otherwise)──→ END
```

```python
from langgraph.graph import StateGraph, START, END

g = StateGraph(GraphState)
g.add_node("scout", scout_node)
g.add_node("researcher", researcher_node)
g.add_node("scorer", scorer_node)
g.add_node("writer", writer_node)
g.add_node("verifier", verifier_node)

g.add_edge(START, "scout")
g.add_edge("scout", "researcher")
g.add_edge("researcher", "scorer")
g.add_conditional_edges("scorer", lambda s: "end" if s["fit"].tier == "cold" else "write",
                        {"end": END, "write": "writer"})
g.add_edge("writer", "verifier")
g.add_conditional_edges("verifier",
    lambda s: "retry" if s["verification"].confidence < 60 and s.get("writer_attempts", 0) < 2 else "done",
    {"retry": "writer", "done": END})

app_graph = g.compile()
```

- On retry, the Writer gets the Verifier's unsupported claims as feedback ("do not repeat these claims").
- Each node appends to `trace` and records its time in `timings_ms`.
- Use `app_graph.stream(state, stream_mode="updates")` in Streamlit so the trace updates live per node.
- Check `cache/<slug>.json` before invoking the graph when `USE_CACHE=true`; save the final state after.
- Wrap every external call in try/except → fall back to cache, push the error to `errors`, never crash.
- Optional (only if time): render the graph with `app_graph.get_graph().draw_mermaid()` and show it in the UI. Judges like seeing the graph.

## 8b. API (`api.py`, FastAPI)

- `POST /run` body `{"company": "Acme", "sender": {...}}` → full RunResult JSON
- `POST /scan` body `{"days": 30, "limit": 5}` → list of `Signal` (Scout only, no full run)
- `GET /health` → `{"ok": true}`

Run: `uvicorn api:app --port 8000 --reload`

## 8c. n8n workflows (`n8n/`)

Run n8n locally: `npx n8n` (or `docker run -it --rm -p 5678:5678 n8nio/n8n`). If n8n runs in Docker, call the API at `http://host.docker.internal:8000`, not `localhost`.

**Workflow 1: Approve (build this one; it's the demo's "action" step)**
1. **Webhook** node, POST, path `triggersdr-approve`. Receives `{company, verified_email, subject, brief, fit, sources}` from the Streamlit Approve button.
2. **Slack** node: post a message to `#outbound` with company, fit score, verified email and source links.
3. **Gmail** node: *Create draft* (not send) with subject + verified body.
4. **Google Sheets** node: append a row (date, company, signal, score, tier, confidence, status = "drafted").
5. **Respond to Webhook**: `{"ok": true}` so the UI can show "Sent to n8n ✅".

**Workflow 2: Daily scan (build only if time remains; otherwise show it as "next step")**
1. **Schedule Trigger**: every weekday 9:00 AM IST.
2. **HTTP Request** → `POST /scan`.
3. **Split Out** the signals → **HTTP Request** → `POST /run` per company.
4. **IF** tier == "hot" → **Slack** digest "3 hot accounts today" with links.

Export both workflows as JSON into `n8n/` so they're in the repo.

Credentials (Slack, Gmail, Sheets) are set up inside n8n's UI with OAuth. Don't put them in `.env`. If OAuth setup eats more than 10 minutes, swap Slack/Gmail nodes for a simple Slack incoming-webhook HTTP node and skip Gmail.

## 9. UI (`app.py`, Streamlit)

- **Sidebar:** sender name, sender company, one-line value prop, ICP rubric (read-only display), "Use cache" toggle.
- **Main:**
  - Text box "Company name" + button **Run**; second button **Scan this week's funding news**.
  - **Agent trace:** `st.status` blocks per agent showing it running → done with time taken. Judges love seeing the handoffs.
  - **Signal card**, **Account brief** (with source chips), **Fit score** (big number + tier badge + reasons).
  - **Email:** original draft vs verified draft side by side; claims list with ✅ / ❌ and source links; confidence %.
  - Buttons: **Approve → n8n** (POSTs to `N8N_APPROVE_WEBHOOK`; n8n posts to Slack, creates a Gmail draft, logs to Sheets), **Copy email**.
  - The UI calls the LangGraph graph directly (import `app_graph`) for live streaming; the FastAPI endpoints are for n8n.
- Show total end-to-end time at the top.

## 10. Build steps (time-boxed)

| Time | Step |
|---|---|
| 0:00–0:15 | Scaffold repo, `.env`, `schemas.py`, `config.py`. Confirm Gemini + Tavily keys work with a 5-line test. Start `npx n8n` in a second terminal so it's ready later. |
| 0:15–0:45 | `tools/search.py`, `tools/scrape.py`, Scout + Researcher nodes. Cache results to JSON. |
| 0:45–1:15 | Scorer + Writer nodes. Wire the LangGraph graph with the cold-lead conditional edge. Run end to end in the terminal on 1 company. |
| 1:15–1:40 | Verifier node + retry loop. Test with a deliberately wrong claim to show it gets caught. |
| 1:40–2:05 | Streamlit UI with live `stream()` trace, cards, side-by-side email. |
| 2:05–2:25 | FastAPI `/run` + n8n Approve workflow (Webhook → Slack → Gmail draft → Sheets). Hook up the Approve button. |
| 2:25–2:45 | Pre-run 5 real recently funded startups; save to cache. Fix prompts. |
| 2:45–3:00 | Rehearse demo. Record a 60-second backup screen recording. |

**If behind schedule, cut in this order:** n8n daily scan workflow → Gmail + Sheets nodes (keep Slack only) → Verifier retry loop (keep the Verifier itself) → scan mode → Firecrawl (use Tavily snippets only) → scorer rubric details. **Never cut the Verifier.**

## 11. Demo script (3–4 min)

1. **Hook (20s):** "Average cold email reply rate in 2025 was under half a percent across 7.5M emails (Belkins). Volume is dead; relevance and timing work."
2. **User (20s):** founder of a Bengaluru seed-stage SaaS doing their own outbound.
3. **Live (90s):** ask a judge to name a startup that raised money recently → Run → show the LangGraph trace node by node → brief → score → email → **Verifier panel catching an unsupported claim** → click Approve → show the Slack message and Gmail draft n8n just created.
4. **Why different (30s):** signal-timed, source-verified, human-approved. Contrast with first-gen AI SDRs (high churn, hallucinations).
5. **Evidence (20s):** responding in 5 vs 30 minutes made a lead 21x likelier to qualify (MIT/InsideSales study); personalising on 2 real details lifted replies ~56% (Hunter, 31M emails).
6. **Business + next (20s):** price per seat or per verified lead; next: CRM sync, more signals (job changes, hiring), WhatsApp channel for India.
7. **Close (10s):** "It's live. Try it on your company."

## 12. Acceptance checklist

- [ ] Typing a company name produces a full RunResult in under ~90 seconds
- [ ] Every brief item and every kept email claim links to a real source URL
- [ ] Verifier visibly removes at least one unsupported claim in a test case
- [ ] Cold leads stop at the scorer (no email written)
- [ ] Approve button triggers the n8n workflow and a Slack message appears
- [ ] App works with `USE_CACHE=true` and no network
- [ ] 5 demo companies cached
- [ ] Backup video recorded

## Sources for pitch stats

- Belkins cold email reply rates: https://belkins.io/blog/cold-email-response-rates
- Hunter personalisation benchmarks (via BeLeaded): https://www.beleaded.com/blog/cold-email-benchmarks/
- Speed-to-lead (MIT/InsideSales, HBR): https://novacallai.com/speed-to-lead-statistics
