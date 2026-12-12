"""TriggerSDR — Streamlit demo UI."""
import time

import streamlit as st

from config import DEFAULT_SENDER, RUBRIC, cfg
from tools import (
    cached_companies, crm_append, crm_contacted, crm_load, load_cache, now, save_cache, slack_post,
)

st.set_page_config(page_title="TriggerSDR", page_icon="🎯", layout="wide")

STEP = {
    "scout": "01 Spots a trigger — Signal Scout",
    "researcher": "02 Does the research — Researcher",
    "scorer": "03 Decides and writes — ICP Scorer",
    "writer": "03 Decides and writes — Writer",
    "verifier": "03 Decides and writes — Verifier",
}

# ---------- sidebar ----------
with st.sidebar:
    st.header("Sender")
    sender = {
        "name": st.text_input("Your name", DEFAULT_SENDER["name"]),
        "company": st.text_input("Your company", DEFAULT_SENDER["company"]),
        "value_prop": st.text_area("One-line value prop", DEFAULT_SENDER["value_prop"]),
    }
    st.header("Options")
    use_cache = st.toggle("Use cache if available", value=cfg("USE_CACHE", "false").lower() == "true")
    inject = st.toggle("Test the Verifier (add a fake claim)", value=False,
                       help="Appends one deliberately unsupported claim to the draft so you can watch the Verifier remove it.")
    st.header("ICP rubric")
    for c, p in RUBRIC:
        st.caption(f"{c} — {p} pts")
    if cached_companies():
        st.header("Cached runs")
        st.caption(", ".join(cached_companies()))

st.title("🎯 TriggerSDR")
st.caption("AI SDRs churned because they spammed and hallucinated. TriggerSDR only writes when there's a fresh "
           "signal, and only says what it can cite.")

company = st.text_input("Company name", placeholder="Type any real company, e.g. one that just raised")
override = True
if company and crm_contacted(company):
    st.warning(f"**{company} is already in the CRM** (contact-history check). Running again may double-contact them.")
    override = st.checkbox("Run anyway")

run = st.button("Run", type="primary", disabled=not company or not override)

# ---------- run ----------
if run:
    st.session_state.pop("approved", None)
    cached = load_cache(company) if use_cache else None
    if cached:
        st.session_state.result = cached
        st.session_state.timings = {"cache": 0}
        st.info("Loaded from cache.")
    else:
        from graph import app_graph

        state = {"company": company, "sender": sender, "inject_test_claim": inject, "sources": [], "errors": []}
        timings = {}
        t0 = time.time()
        try:
            last = time.time()
            for update in app_graph.stream(state, stream_mode="updates"):
                for node, delta in update.items():
                    ms = int((time.time() - last) * 1000)
                    last = time.time()
                    timings[node] = ms
                    state.update(delta or {})
                    with st.status(f"{STEP.get(node, node)} · {ms / 1000:.1f}s", state="complete"):
                        if node == "scout":
                            st.write(state["signal"].summary)
                        elif node == "researcher":
                            st.write(state["brief"].what_they_do)
                        elif node == "scorer":
                            st.write(f"Fit {state['fit'].score}/100 · {state['fit'].tier}")
                        elif node == "writer":
                            st.write(state["draft"].subject)
                        elif node == "verifier":
                            st.write(f"Confidence {state['verification'].confidence}%")
            timings["total"] = int((time.time() - t0) * 1000)
            save_cache(company, state)
            st.session_state.result = state
            st.session_state.timings = timings
        except Exception as e:
            st.error(f"Pipeline error: {type(e).__name__}: {str(e)[:300]}")
            fallback = load_cache(company)
            if fallback:
                st.warning("Showing the last cached result instead.")
                st.session_state.result = fallback
                st.session_state.timings = {"cache": 0}

# ---------- results ----------
res = st.session_state.get("result")
if res:
    src = {s.id: s for s in res.get("sources", [])}

    def chips(ids):
        return " ".join(f"[{i}]({src[i].url})" for i in ids if i in src)

    total = st.session_state.get("timings", {}).get("total")
    if total:
        st.success(f"End-to-end: {total / 1000:.1f}s")
    for e in res.get("errors", []):
        st.caption(f"⚠️ {e}")

    sig = res.get("signal")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("01 Signal")
        if sig:
            badge = "🟢 fresh" if sig.found and sig.fresh else "⚪ not fresh / none"
            st.markdown(f"**{sig.signal_type.upper()}** · {sig.date or 'date unknown'} · {badge}")
            st.write(sig.summary)
            st.markdown(chips(sig.source_ids))
    with c2:
        fit = res.get("fit")
        st.subheader("03 Fit score")
        if fit:
            st.metric("ICP fit", f"{fit.score}/100", fit.tier.upper())
            for r in fit.reasons:
                st.caption(r)

    brief = res.get("brief")
    if brief:
        with st.expander("02 Account brief", expanded=True):
            st.write(f"**What they do:** {brief.what_they_do}")
            st.write(f"**Stage / size:** {brief.stage_and_size}")
            if brief.recent_events:
                st.write("**Recent events:** " + "; ".join(brief.recent_events))
            if brief.likely_pains:
                st.write("**Likely pains:** " + "; ".join(brief.likely_pains))
            st.markdown("Sources: " + chips(brief.source_ids))

    if fit and fit.tier == "cold":
        st.info("❄️ Cold lead: no email written. TriggerSDR only writes on a fresh signal and a real fit.")

    draft, ver = res.get("draft"), res.get("verification")
    if draft and ver:
        st.subheader("03 Email — draft vs verified")
        a, b = st.columns(2)
        with a:
            st.markdown("**Writer draft**")
            st.text_area("draft", f"Subject: {draft.subject}\n\n{draft.body}", height=260, disabled=True,
                         label_visibility="collapsed")
        with b:
            st.markdown(f"**Verified** · confidence {ver.confidence}%")
            st.code(f"Subject: {draft.subject}\n\n{ver.revised_body}", language=None, wrap_lines=True)
        st.markdown("**Verifier claims**")
        for c in ver.claims:
            if c.supported:
                link = f" — [{c.source_id}]({src[c.source_id].url})" if c.source_id in src else ""
                st.markdown(f"✅ {c.text}{link}")
            else:
                st.markdown(f"❌ ~~{c.text}~~ — removed{': ' + c.note if c.note else ''}")

        st.subheader("04 Takes the action")
        if st.session_state.get("approved"):
            st.success(st.session_state.approved)
        elif st.button("✅ Approve → CRM + Slack", type="primary"):
            crm_append({
                "date": now(), "company": res["company"], "signal": sig.summary if sig else "",
                "score": fit.score, "tier": fit.tier, "confidence": ver.confidence, "status": "drafted (approved)",
            })
            sources_txt = "\n".join(f"• {src[c.source_id].url}" for c in ver.claims if c.supported and c.source_id in src)
            ok, msg = slack_post(
                f"*TriggerSDR: approved draft for {res['company']}* (fit {fit.score}, {fit.tier}, "
                f"confidence {ver.confidence}%)\n*Signal:* {sig.summary if sig else ''}\n"
                f"*Subject:* {draft.subject}\n```{ver.revised_body}```\n*Sources:*\n{sources_txt}"
            )
            st.session_state.approved = f"CRM row added. {'Slack alert sent ✅' if ok else 'Slack: ' + msg}. Email stays a draft (never auto-sent)."
            st.rerun()

st.subheader("Mock CRM")
st.dataframe(crm_load(), width="stretch", hide_index=True)
