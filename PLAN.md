# PLAN.md — TriggerSDR architecture

> **Superseded for today (12:49):** `AGENTS.md` OVERRIDE + `TriggerSDR_BUILD_SPEC.md` are the source of truth. Deadline 1:30 PM, Streamlit Cloud, Slack webhook + mock CRM CSV. Items here not in the override are next steps.


How TriggerSDR is built. For what and why, see `PRD.md`; for build order, see `TASKS.md`.

## 1. Overview

```
Streamlit UI (app.py)
   │  company name
   ▼
LangGraph StateGraph (triggersdr/graph.py)
   do_not_send ──blocked──► END (show reason)
      │ ok
   signal_scout ──no fresh signal──► END ("not writing")
      │
   researcher → icp_scorer → writer → verifier → rationale → END
   ▼
UI shows the results, then human review: Send / Edit / Cancel
   │
actions.py (plain functions, outside the graph)
   log_action → outreach_log.json
   on Send: follow_ups
   on Edit: edit_memory → style.json
   optional: slack.post()
```

**Why the graph ends before human review:** it keeps Streamlit simple. The UI holds the result in `st.session_state` and calls the action functions when a button is clicked, so nothing can continue without a click. LangGraph `interrupt()` + `MemorySaver` is an optional upgrade, not required.

**Plan B:** if LangGraph causes friction for more than about 10 minutes, `graph.py` becomes a plain function that calls the same nodes in the same order, with the same state dict.

## 2. Directory structure

```
GTM/
├── AGENTS.md  PRD.md  PLAN.md  TASKS.md  memory.md
├── pyproject.toml           # uv project, Python 3.12
├── .env.example             # key names only, never real keys
├── .env                     # real keys (git-ignored)
├── app.py                   # Streamlit UI
├── triggersdr/
│   ├── __init__.py
│   ├── config.py            # loads .env: USE_CACHE, GEMINI_MODEL, FRESH_DAYS, keys
│   ├── schemas.py           # all Pydantic models (section 3)
│   ├── state.py             # GraphState TypedDict
│   ├── graph.py             # builds and compiles the StateGraph; run_company()
│   ├── llm.py               # Gemini wrapper: structured_call(prompt, schema)
│   ├── store.py             # JSON read/append for memory/, data/, cache/
│   ├── cache.py             # get/put cache/<slug>.json, slugify()
│   ├── trace.py             # @traced decorator: timing, status, errors → state.trace
│   ├── playbooks.py         # customer / warm / cold writing rules
│   ├── prompts.py           # all prompt templates in one place
│   ├── tools/
│   │   ├── search.py        # Tavily: news + web search → list[Source]
│   │   ├── scrape.py        # Firecrawl, falling back to requests + bs4 → page text
│   │   └── slack.py         # incoming-webhook post (optional)
│   ├── nodes/
│   │   ├── do_not_send.py
│   │   ├── signal_scout.py
│   │   ├── researcher.py
│   │   ├── icp_scorer.py
│   │   ├── writer.py
│   │   ├── verifier.py
│   │   └── rationale.py
│   └── actions.py           # log_action, follow_ups, edit_memory
├── data/
│   ├── icp.json             # seller product + ICP (filled in at the event)
│   └── customers.json       # existing customers (list of names/domains)
├── memory/
│   ├── outreach_log.json    # every Send/Edit/Cancel/override
│   └── style.json           # StyleObservations from edits
├── cache/
│   └── <slug>.json          # full run results, one per company
├── evals/
│   ├── scenarios.json
│   ├── fixtures/            # mocked inputs for evals (e.g., the unsupported-claim case)
│   └── run_evals.py
└── scripts/
    └── precache.py          # runs and caches the 5 demo companies
```

## 3. Data models (`triggersdr/schemas.py`, Pydantic v2)

Agents refer to evidence by `source_id` only. Every source is registered once in `state["sources"]`.

```python
class Source(BaseModel):
    source_id: str                 # "S1", "S2", ... unique within a run
    url: HttpUrl
    title: str
    snippet: str                   # text the claim is checked against
    published: date | None = None
    via: Literal["tavily", "firecrawl", "bs4", "cache"]

class DoNotSendResult(BaseModel):
    blocked: bool
    reason: str | None = None      # "contacted 3 days ago", "existing customer", "cancelled on 2026-12-12"
    relationship: Literal["customer", "warm", "cold"]
    last_contact: datetime | None = None

class Signal(BaseModel):
    found: bool
    kind: Literal["funding", "hiring", "launch", "exec_change", "other"] | None = None
    summary: str | None = None     # "Raised $12M Series A led by X"
    when: date | None = None
    source_ids: list[str] = []
    fresh: bool = False            # when >= today - FRESH_DAYS

class Fact(BaseModel):
    text: str
    source_ids: list[str]          # at least 1

class CompanyBrief(BaseModel):
    company: str
    domain: str | None = None
    one_liner: str
    facts: list[Fact]

class FitScore(BaseModel):
    score: int                     # 0–100
    tier: Literal["A", "B", "C"]
    reasons: list[str]             # each one names an ICP criterion
    disqualifiers: list[str] = []

class Sentence(BaseModel):
    text: str
    kind: Literal["fact", "connective"]   # greeting, ask and sign-off are "connective"
    source_ids: list[str] = []            # required when kind == "fact"

class Draft(BaseModel):
    subject: str
    sentences: list[Sentence]
    playbook: Literal["customer", "warm", "cold"]
    style_applied: list[str] = []  # implied_preference values from style.json

class RemovedClaim(BaseModel):
    text: str
    reason: str                    # "no source_id", "source S3 does not mention ARR"

class Verification(BaseModel):
    kept: list[Sentence]
    removed: list[RemovedClaim]
    subject: str
    body: str                      # rebuilt from the kept sentences

class Rationale(BaseModel):
    angle: str
    why: str
    signal_used: str
    source_ids: list[str]

class FollowUp(BaseModel):
    day_offset: int                # 3, 7
    subject: str
    body: str

class StyleObservation(BaseModel):
    what_changed: str
    implied_preference: str
    example: str | None = None
    created_at: datetime

class LogEntry(BaseModel):
    company: str
    slug: str
    action: Literal["send", "edit", "cancel", "override"]
    at: datetime
    subject: str | None = None
    body: str | None = None

class TraceEvent(BaseModel):
    node: str
    status: Literal["ok", "cached", "error", "skipped"]
    ms: int
    note: str | None = None        # error message or fallback used
```

### Graph state (`triggersdr/state.py`)

```python
class GraphState(TypedDict, total=False):
    company: str
    slug: str
    override_dns: bool
    dns: DoNotSendResult
    sources: dict[str, Source]                 # source_id → Source
    signal: Signal
    brief: CompanyBrief
    fit: FitScore
    draft: Draft
    verification: Verification
    rationale: Rationale
    trace: Annotated[list[TraceEvent], operator.add]
```

### Local JSON files

- `data/icp.json`: `{ "seller": {"product": "", "value_prop": ""}, "industries": [], "stages": [], "employee_range": [min, max], "geos": [], "disqualifiers": [] }`
- `data/customers.json`: `["acme.com", "Acme"]`
- `memory/outreach_log.json`: `list[LogEntry]`
- `memory/style.json`: `list[StyleObservation]`
- `cache/<slug>.json`: the final `GraphState` serialised (sources, signal, brief, fit, draft, verification, rationale)

## 4. Node contracts

Each node is a subagent: limited tools in, one Pydantic model out. Nodes never raise. On error they fall back to the cache, add a `TraceEvent(status="error")` and return what they can.

| Node | Tools | Reads | Writes |
|------|-------|-------|--------|
| `do_not_send` | none (local JSON) | company, override_dns | dns |
| `signal_scout` | Tavily news (last FRESH_DAYS) | company | signal, sources |
| `researcher` | Tavily web, Firecrawl/bs4 on the homepage | company, sources | brief, sources |
| `icp_scorer` | Gemini | brief, signal, icp.json | fit |
| `writer` | Gemini | brief, signal, fit, dns.relationship, playbooks, style.json | draft |
| `verifier` | Gemini + code checks | draft, sources | verification |
| `rationale` | Gemini | signal, brief, fit, verification | rationale |

**Routing:**
- After `do_not_send`: if `dns.blocked` and not `override_dns`, go to END.
- After `signal_scout`: if not (`signal.found` and `signal.fresh`), go to END.

**How the Verifier works:**
1. **Code check:** every `fact` sentence must have at least one `source_id`, and each ID must exist in `state.sources`. Otherwise the sentence is removed with reason "no source".
2. **LLM check:** for each remaining fact sentence, Gemini gets the sentence plus the snippets of its sources and returns `supported: bool` + `reason`. Unsupported sentences are removed.
3. **Rebuild:** the body is rebuilt from the kept sentences in order. If no fact sentences survive, flag "draft has no verified claims; don't send".

**Edit memory (`actions.edit_memory`):**
1. `difflib` ratio between the verified body and the edited body. If the change is under about 10% of characters, skip it.
2. Otherwise Gemini returns a `StyleObservation`, which is appended to `style.json`.
3. The Writer injects the most recent 5 observations into its prompt.

## 5. Dependencies and integrations

Managed with **uv**, on **Python 3.12** (the system Python 3.15 is too new for some libraries).

| Package | Purpose |
|---------|---------|
| `langgraph` | Pipeline orchestration |
| `langchain-google-genai` | Gemini Flash with `with_structured_output(Model)` |
| `tavily-python` | News + web search |
| `firecrawl-py` | Homepage scraping to markdown |
| `requests`, `beautifulsoup4` | Scraping fallback |
| `pydantic>=2` | Schemas |
| `streamlit` | UI |
| `python-dotenv` | Loads `.env` |
| `ruff` (dev) | Lint/format |

**Environment (`.env`):**
```
GOOGLE_API_KEY=        # from AI Studio
TAVILY_API_KEY=
FIRECRAWL_API_KEY=     # optional; bs4 fallback
SLACK_WEBHOOK_URL=     # optional
GEMINI_MODEL=          # the current Gemini Flash model ID from AI Studio
USE_CACHE=false
FRESH_DAYS=90
```

**Credit budget (free tiers):** Tavily and Firecrawl have 1,000 credits/month each. One run uses roughly 2–4 Tavily searches and 1 Firecrawl scrape, so building plus demoing fits comfortably. Cache aggressively.

## 6. Error handling and offline mode

- Every external call goes through one wrapper: try the call; on failure load `cache/<slug>.json` for that node's output; record a `TraceEvent` with the error text (no keys).
- `USE_CACHE=true`: the nodes read straight from the cache and make no network calls. The trace shows `cached`.
- Every successful run is written to `cache/<slug>.json`.
