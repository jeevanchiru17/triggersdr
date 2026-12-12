"""LangGraph pipeline: scout → researcher → scorer → (cold? END) → writer → verifier."""
from datetime import date

from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph

from config import FRESH_DAYS, GEMINI_MODEL, HOT, RUBRIC, WARM, cfg
from schemas import (
    AccountBrief, Claim, EmailDraft, FitScore, GraphState, RubricScore, Signal, Verification,
)
from tools import add_sources, format_sources, scrape, search

# Labelled test fixture: a deliberately unsupported claim, used only when the
# "Test the Verifier" toggle is on, to show the Verifier removing it.
TEST_CLAIM = " Also, congrats on crossing $50M in ARR last quarter."


def llm(schema, prompt: str, temperature: float = 0.2):
    model = ChatGoogleGenerativeAI(model=GEMINI_MODEL, temperature=temperature, google_api_key=cfg("GOOGLE_API_KEY"))
    return model.with_structured_output(schema).invoke(prompt)


def _err(state: GraphState, msg: str) -> list[str]:
    return list(state.get("errors", [])) + [msg]


# ---------- 01 Spots a trigger ----------

def scout_node(state: GraphState) -> dict:
    company, errors, sources = state["company"], list(state.get("errors", [])), list(state.get("sources", []))
    for q in (f'"{company}" funding raised round', f'"{company}" hiring sales growth'):
        try:
            sources = add_sources(sources, search(q, topic="news", days=FRESH_DAYS))
        except Exception as e:
            errors.append(f"scout search failed: {type(e).__name__}")
    prompt = f"""Today is {date.today()}. Find the freshest buying signal for the company "{company}".
Use ONLY these sources (each has an id). A signal is fresh if it happened within {FRESH_DAYS} days of today.
Prefer funding over hiring over launch. If no source clearly describes such an event for this exact company,
set found=false, signal_type="none". Never guess dates or amounts. List the ids that support the signal.

SOURCES:
{format_sources(sources)}"""
    signal = llm(Signal, prompt)
    return {"signal": signal, "sources": sources, "errors": errors}


# ---------- 02 Does the research ----------

def researcher_node(state: GraphState) -> dict:
    company, sig = state["company"], state["signal"]
    errors, sources = list(state.get("errors", [])), list(state.get("sources", []))
    try:
        sources = add_sources(sources, search(f"{company} company product customers", topic="general", max_results=4))
    except Exception as e:
        errors.append(f"research search failed: {type(e).__name__}")
    if sig.domain:
        base = sig.domain if sig.domain.startswith("http") else f"https://{sig.domain}"
        for url in (base, base.rstrip("/") + "/careers"):
            text = scrape(url)
            if text:
                sources = add_sources(sources, [{"url": url, "title": f"{company} website: {url}", "content": text}])
            else:
                errors.append(f"scrape failed: {url}")
    prompt = f"""You are a B2B sales researcher. Using ONLY the sources provided (each has an id), write an AccountBrief
for "{company}". Every item must be traceable to a source id listed in source_ids. If something isn't in the
sources, leave it out. Do not guess company size or revenue (write "unknown" if not stated).

SIGNAL: {sig.summary} ({sig.date})

SOURCES:
{format_sources(sources, 2500)}"""
    return {"brief": llm(AccountBrief, prompt), "sources": sources, "errors": errors}


# ---------- 03 Decides and writes ----------

def scorer_node(state: GraphState) -> dict:
    rubric = "\n".join(f"- {c}: max {p} points" for c, p in RUBRIC)
    sig, brief = state["signal"], state["brief"]
    prompt = f"""Score this account against the rubric. For each rubric line give points (0 to max) and a one-line
reason citing the brief or signal. Never award points without evidence. If the signal is not fresh, the funding
line gets 0.

RUBRIC:
{rubric}

SIGNAL: {sig.model_dump_json()}
BRIEF: {brief.model_dump_json()}"""
    rs: RubricScore = llm(RubricScore, prompt)
    caps = dict(RUBRIC)
    total = 0
    reasons = []
    for line in rs.lines:
        pts = max(0, min(line.points, caps.get(line.criterion, line.points)))
        total += pts
        reasons.append(f"{line.criterion}: +{pts} ({line.reason})")
    total = min(total, 100)
    if not (sig.found and sig.fresh):
        total = min(total, WARM - 1)  # no fresh trigger → never write
        reasons.append("No fresh signal: capped as cold (TriggerSDR only writes on a fresh trigger)")
    tier = "hot" if total >= HOT else "warm" if total >= WARM else "cold"
    return {"fit": FitScore(score=total, tier=tier, reasons=reasons)}


def writer_node(state: GraphState) -> dict:
    s, sig, brief = state["sender"], state["signal"], state["brief"]
    prompt = f"""Write a cold email from {s['name']} at {s['company']} ({s['value_prop']}) to the founder/head of growth
at {state['company']}.
Rules: max 90 words. Open with the specific signal. Include exactly 2 specific, business-relevant details from the
brief. One clear, low-friction CTA (15-min call). No flattery, no "I hope this finds you well", no made-up numbers.
Plain text. Use only facts from the signal and brief.

SIGNAL: {sig.summary} ({sig.date})
BRIEF: {brief.model_dump_json()}"""
    draft: EmailDraft = llm(EmailDraft, prompt, temperature=0.6)
    if state.get("inject_test_claim"):
        draft = EmailDraft(subject=draft.subject, body=draft.body.rstrip() + TEST_CLAIM)
    return {"draft": draft}


def verifier_node(state: GraphState) -> dict:
    sources = state.get("sources", [])
    prompt = f"""You are a strict fact-checker. Split the email into atomic factual claims about the recipient company
"{state['company']}". For each claim, find a source snippet that DIRECTLY supports it and return its id. If no
snippet supports it, mark supported=false and explain in note. Then produce revised_body: keep the email's tone
and length, remove every unsupported claim. Claims about the sender's own product don't need sources and should
not be listed.

EMAIL:
{state['draft'].body}

SOURCES:
{format_sources(sources, 2500)}"""
    v: Verification = llm(Verification, prompt)
    # Code check: a cited id must exist in the registry, else the claim is unsupported.
    ids = {src.id for src in sources}
    claims = [
        c if (not c.supported or c.source_id in ids)
        else Claim(text=c.text, supported=False, source_id=None, note="cited source id does not exist")
        for c in v.claims
    ]
    confidence = round(100 * sum(c.supported for c in claims) / len(claims)) if claims else 0
    return {"verification": Verification(claims=claims, revised_body=v.revised_body, confidence=confidence)}


def build_graph():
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
    g.add_edge("verifier", END)
    return g.compile()


app_graph = build_graph()

if __name__ == "__main__":
    import sys

    from config import DEFAULT_SENDER

    out = app_graph.invoke({"company": sys.argv[1] if len(sys.argv) > 1 else "Razorpay", "sender": DEFAULT_SENDER})
    for k in ("signal", "fit", "draft", "verification"):
        if k in out:
            print(f"\n== {k} ==\n{out[k].model_dump_json(indent=2)}")
    print("errors:", out.get("errors"))
