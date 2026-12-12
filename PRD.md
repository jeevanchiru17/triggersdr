# PRD.md — TriggerSDR

> **Superseded for today (12:49):** `AGENTS.md` OVERRIDE + `TriggerSDR_BUILD_SPEC.md` are the source of truth. Deadline 1:30 PM, Streamlit Cloud, Slack webhook + mock CRM CSV. Items here not in the override are next steps.


**What it is:** a signal-to-meeting GTM agent. It writes outreach only when there's a fresh signal, and only says what it can cite.
**Built for:** Airtribe "Ship Your First GTM Agent" sprint, Bengaluru, Sat 12 Dec 2026. Demo by ~2:45 PM.
**Related files:** `PLAN.md` (how it's built), `TASKS.md` (build order), `AGENTS.md` (coding rules), `memory.md` (background).

## 1. Problem and goal

Cold outreach mostly fails because it's generic and badly timed: average reply rates sit around 0.45% (Belkins, 2025). First-generation AI SDRs made this worse. They sent at volume and made up facts, and reportedly lost customers fast. Outreach works when it's relevant, timely and true.

**Goal:** given a company name, TriggerSDR checks whether it should reach out at all, finds a fresh trigger (such as new funding), researches the company, scores its fit, and drafts a short email. Every factual claim in the email must link to a real source. A person approves every email before it goes anywhere.

**Success criteria (for the demo):**
- A company name returns a complete, verified draft in under ~90 seconds.
- 100% of the claims kept in the email link to a real source URL.
- The Verifier visibly removes at least one unsupported claim in a test case.
- An already-contacted company is stopped before any drafting, with a visible reason.
- Nothing is sent without a click. Every Send, Edit and Cancel is logged.
- The whole demo runs offline from cache.

## 2. User

**Primary user:** a founder or SDR at an early-stage B2B startup who does their own outbound. They want a few well-timed, credible emails a day, not a spam cannon. They review every email before it goes out.

## 3. Non-negotiables

Taken from LangChain's GTM agent rulebook (https://www.langchain.com/blog/how-we-built-langchains-gtm-agent), plus our own Verifier rule:

1. **Human in the loop.** The agent only drafts. Nothing is sent without an explicit Send click, and there's no timeout auto-send.
2. **Check reasons not to send first.** Contact history and the customer list are checked before any research.
3. **Every claim cited.** The Verifier drops any claim that a source doesn't support.

## 4. User flows

### Flow A — single company (the main demo)
1. The user types a company name (for example, one a judge names) and clicks **Run**.
2. **Do-not-send check.** If the company was contacted in the last 14 days, is already a customer, or was cancelled before, the run stops and shows why. The user can override with "Run anyway". The override is logged.
3. The **agent trace** fills in live, one step at a time: signal → research → fit score → draft → verification → rationale.
4. If no fresh signal is found, the run stops with "No fresh trigger: not writing", and no draft is made.
5. The user sees:
   - the **signal** (what happened, when, with a source link)
   - the **company brief** (cited facts)
   - the **fit score** (0–100, with reasons)
   - the **draft before and after verification**, with removed claims struck through and the reason for each
   - the **rationale** (why this angle, which signal and sources)
   - any **style notes** applied from past edits
6. The user chooses one of:
   - **Send.** This marks it as approved, copies it to the clipboard, logs it and shows 2 follow-up drafts. Nothing is emailed by the app.
   - **Edit.** The user edits inline, then clicks Send. The edit is logged and the edit-memory step learns from it.
   - **Cancel.** This is logged, and the company is blocked from future runs.
7. Optional: post the approved draft to Slack through a webhook.

### Flow B — learning from an edit (demo moment)
1. The user shortens a draft and removes the buzzwords, then sends it.
2. TriggerSDR saves a style note, for example "prefers under 80 words, no 'synergy'".
3. On the next company, the draft follows that preference and the UI shows "Applied: prefers under 80 words…".

### Flow C — scan mode (cuttable)
1. The user clicks **Scan**. TriggerSDR searches news for recently funded startups that match the ICP.
2. It shows a ranked list. Clicking a company runs Flow A.

## 5. MVP features

| # | Feature | Notes |
|---|---------|-------|
| F1 | Do-not-send check | Reads the contact log + customer list; can end the run early |
| F2 | Signal Scout | Finds a fresh funding, hiring or launch signal through Tavily news search |
| F3 | Researcher | Builds a cited company brief from the company site + news (Tavily, Firecrawl) |
| F4 | ICP Scorer | 0–100 score + reasons, measured against `data/icp.json` |
| F5 | Relationship-aware Writer | Customer, warm or cold playbook; cold emails under 120 words, one ask |
| F6 | **Verifier** | Checks each factual sentence against its sources and drops unsupported ones. **Never cut.** |
| F7 | Rationale | Why this angle, which signal, which sources |
| F8 | Human review | Send, Edit or Cancel. No auto-send |
| F9 | Action log | Every action is saved to `memory/outreach_log.json` |
| F10 | Edit memory | Learns style from edits and applies it to later drafts |
| F11 | Follow-ups | 2 follow-up drafts after Send, copy-only |
| F12 | Offline cache | `USE_CACHE=true` runs the whole app with no network |
| F13 | Agent trace | Shows each step's status, time, output and any errors |
| F14 | Evals | Offline scenario suite run before demoing |
| F15 | Slack post | Optional webhook notification of approved drafts |
| F16 | Scan mode | Optional |

## 6. Out of scope (do not build)

- Sending email (SMTP, Gmail API, sequencing tools) or any auto-send
- LinkedIn scraping or LinkedIn data of any kind
- Email address finding or enrichment (e.g., Hunter)
- Auth, user accounts, multi-user support, teams
- Databases (Postgres, SQLite, vector DBs). Local JSON files only
- CRM sync (Salesforce, HubSpot). Mentioned in the pitch as a next step
- Interactive Slack app with approval buttons (an incoming webhook can only post)
- WhatsApp channel, job-change signals, account-intelligence reports (next steps for the pitch)
- Fine-tuning, RAG pipelines, embeddings
- Polished design, mobile layout, deployment beyond running locally

## 7. Open questions (decide at the event)

- **Who is the demo seller?** The ICP and the email pitch need a product to sell. Fill in `data/icp.json` (product, target industries, stage, size, geography). Don't invent one; decide with the organisers' challenge in mind.
- **How fresh is fresh?** Default: a signal from the last 90 days. Adjust if the demo companies need it.
- **Judging criteria** have not been confirmed. Ask at check-in and adjust the demo order.
