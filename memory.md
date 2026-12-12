# memory.md — Project context

## Who

- **Builder:** Jeevan H R, Bangalore. M.Tech (Computer Networks & Engineering) at Ramaiah Institute of Technology; B.E in AIML.
- **Relevant skills:** Python, FastAPI, Google ADK, LangChain, LangGraph, CrewAI, MCP, RAG, React, AWS/GCP, Docker.
- **Relevant past project:** multi-agent AI fraud detection system (4th place, Google ADK Community Hackathon Bengaluru). The same detect → investigate → verify → act pattern is reused here.
- **Tools available:** GitHub Pro + Student Developer Pack (Copilot, cloud credits), Claude Pro, Google Pro, Notion Pro. Note: Google Pro doesn't include Gemini API access, so a separate API key from AI Studio is needed.

## Event

- **Name:** Ship Your First GTM Agent – Bengaluru Edition (Airtribe)
- **When:** Saturday 12 Dec 2026, 11 AM–3 PM (arrive by 10:45)
- **Where:** Airtribe office, 2nd Floor, Olsen Spaces, 1810, 13th Cross Rd, HSR Layout, Bengaluru
- **Format:** 3-hour build sprint. Pick a growth challenge, build an AI-powered GTM agent, ship it.
- **Actual schedule:** build 11:30 AM–1:30 PM (2 hours), teams of 3–4, then a 5-minute live demo. Jury + audience both score.
- **Challenge:** ship a working GTM agent that takes one real weekly job off a sales or marketing team, from trigger to an output they'd use, run live on a fresh input.
- **Strong build =** real input (not one hard-coded example), ends in an action (email draft, CRM update, alert), human in the loop before anything reaches a customer. Draft emails only; never send to real prospects. Mock CRM data is fine.
- **Deliverables by 1:30 PM:** (1) the GTM job: who does it today, how by hand, what the agent does instead; (2) a live URL, run on a fresh input in the room; (3) every team member posts on X or LinkedIn with the live link.
- **Judges' framing of a GTM agent:** 01 spots a trigger → 02 does the research → 03 decides and writes → 04 takes the action.

## Decision

Building **TriggerSDR**, a signal-to-meeting agent:
Signal Scout (funding news) → Researcher → ICP Scorer → Writer → **Verifier** (every claim must cite a source) → human approves the draft.

**Stack decision:** LangGraph for the agent graph (with a skip-cold-leads branch and a Verifier → Writer retry loop), Gemini Flash, Tavily, Firecrawl, FastAPI, Streamlit for the demo, and **n8n** for automation: the Approve button fires an n8n webhook that posts to Slack, creates a Gmail draft and logs to Google Sheets; an optional n8n schedule runs daily funding scans. LangGraph = the brain, n8n = the hands.

**Pitch line:** "AI SDRs churned because they spammed and hallucinated. TriggerSDR only writes when there's a fresh signal, and only says what it can cite."

**Runner-up ideas (backup if the theme changes):**
1. AI-Search Visibility (GEO) auditor: does ChatGPT/Gemini recommend your brand vs competitors, and what content to publish to fix it.
2. Speed-to-lead inbound SDR: replies to a demo-form lead with a researched, personalised email in under 60 seconds.

**Today's build (time-cut):** Streamlit Cloud deploy for the live URL; Slack webhook called directly + mock CRM CSV for the action. FastAPI and n8n moved to "next steps".

**GTM job statement:** Today, founders and SDRs spend hours every week reading funding news, researching each company and hand-writing outreach that's often late or generic. TriggerSDR spots a fresh funding or hiring signal, researches the company, scores the fit and drafts an email where every claim cites a source. A person approves before it goes to Slack and the CRM.

**Pivots considered (not chosen unless the core graph is already running):**
- Reddit pain-point leads: Tavily `site:reddit.com` finds people describing a problem your product solves → draft a helpful reply (never auto-post or DM).
- Local services (clinics, real estate, solar): funding signals don't exist for them; speed-to-lead inbound form agent is the right fit there. Skip the SEO audit agent today.

## Key evidence for the pitch (treat vendor stats as directional)

- Average cold email reply rate ~0.45% across 7.5M emails in 2025 (Belkins). Generic volume doesn't work.
- Two real personalised details lifted replies from 3.6% to 5.6% (Hunter, 31M emails).
- Responding in 5 vs 30 minutes made a lead 21x likelier to qualify (MIT/InsideSales study, old and phone-based).
- Meta-analysis: LLM messages persuade about as well as humans, not better. The edge comes from relevance and timing.
- Gartner: 73% of B2B buyers avoid suppliers who send irrelevant outreach.
- First-gen AI SDRs (11x, Artisan) faced reported high churn and hallucination problems, which is why human-in-the-loop + verification is the angle.

## Free-tier limits (checked Dec 2026)

- Tavily: 1,000 credits/month
- Firecrawl: 1,000 credits/month
- Serper: 2,500 one-time queries
- Hunter: 50 credits/month
- Gemini: free tier exists; check per-project limits in AI Studio

## Demo plan

Hook stat → user persona → live run on a startup a judge names → show agent trace → Verifier catching an unsupported claim → why it's different → evidence → business model (per seat or per verified lead) → next steps (CRM sync, job-change signals, WhatsApp channel for India).

Pre-cache 5 real recently funded startups and record a 60-second backup video in case the live demo fails.

## Files

- `TriggerSDR_BUILD_SPEC.md`: full build spec (schemas, agents, prompts, UI, timeline)
- `AGENT.md`: rules for the coding agent
- `memory.md`: this file
