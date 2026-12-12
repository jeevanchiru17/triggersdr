"""External calls (Tavily, Firecrawl/bs4, Slack) + cache + mock CRM. Every call is wrapped."""
import json
import os
import re
from datetime import datetime

import httpx
import pandas as pd

from config import CACHE_DIR, CRM_PATH, cfg
from schemas import MODELS, Source

CRM_COLS = ["date", "company", "signal", "score", "tier", "confidence", "status"]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "company"


# ---------- search / scrape ----------

def search(query: str, topic: str = "news", days: int | None = None, max_results: int = 5) -> list[dict]:
    """Tavily search. Returns [] on failure (caller logs the error)."""
    from tavily import TavilyClient

    client = TavilyClient(api_key=cfg("TAVILY_API_KEY"))
    kwargs = {"topic": topic, "max_results": max_results}
    if days and topic == "news":
        kwargs["days"] = days
    return client.search(query, **kwargs).get("results", [])


def scrape(url: str, limit: int = 4000) -> str:
    """Firecrawl first, then httpx + bs4. Returns '' if both fail."""
    key = cfg("FIRECRAWL_API_KEY")
    if key:
        try:
            try:
                from firecrawl import Firecrawl

                doc = Firecrawl(api_key=key).scrape(url, formats=["markdown"])
            except ImportError:
                from firecrawl import FirecrawlApp

                doc = FirecrawlApp(api_key=key).scrape_url(url, formats=["markdown"])
            text = getattr(doc, "markdown", None) or (doc.get("markdown") if isinstance(doc, dict) else "")
            if text:
                return text[:limit]
        except Exception:
            pass
    try:
        from bs4 import BeautifulSoup

        r = httpx.get(url, timeout=10, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
        soup = BeautifulSoup(r.text, "html.parser")
        for t in soup(["script", "style", "nav", "footer"]):
            t.decompose()
        return " ".join(soup.get_text(" ").split())[:limit]
    except Exception:
        return ""


def add_sources(sources: list[Source], results: list[dict]) -> list[Source]:
    """Register search results as Sources with ids S1, S2... (dedup by URL)."""
    out = list(sources)
    seen = {s.url for s in out}
    for r in results:
        url = r.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        snippet = (r.get("content") or "")[:1500]
        if r.get("published_date"):
            snippet = f"(published {r['published_date']}) {snippet}"
        out.append(Source(id=f"S{len(out) + 1}", url=url, title=r.get("title") or url, snippet=snippet))
    return out


def format_sources(sources: list[Source], max_chars: int = 1200) -> str:
    return "\n\n".join(f"[{s.id}] {s.title} ({s.url})\n{s.snippet[:max_chars]}" for s in sources) or "(no sources)"


# ---------- cache ----------

def save_cache(company: str, state: dict) -> None:
    os.makedirs(CACHE_DIR, exist_ok=True)
    data = {}
    for k, v in state.items():
        if hasattr(v, "model_dump"):
            data[k] = v.model_dump(mode="json")
        elif k == "sources":
            data[k] = [s.model_dump(mode="json") for s in v]
        else:
            data[k] = v
    with open(os.path.join(CACHE_DIR, f"{slugify(company)}.json"), "w") as f:
        json.dump(data, f, indent=2)


def load_cache(company: str) -> dict | None:
    path = os.path.join(CACHE_DIR, f"{slugify(company)}.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        data = json.load(f)
    state = dict(data)
    state["sources"] = [Source(**s) for s in data.get("sources", [])]
    for k, model in MODELS.items():
        if data.get(k):
            state[k] = model(**data[k])
    return state


def cached_companies() -> list[str]:
    if not os.path.isdir(CACHE_DIR):
        return []
    names = []
    for f in sorted(os.listdir(CACHE_DIR)):
        if f.endswith(".json"):
            try:
                with open(os.path.join(CACHE_DIR, f)) as fh:
                    names.append(json.load(fh).get("company", f[:-5]))
            except Exception:
                pass
    return names


# ---------- mock CRM + Slack (the action step) ----------

def crm_load() -> pd.DataFrame:
    if os.path.exists(CRM_PATH):
        return pd.read_csv(CRM_PATH)
    return pd.DataFrame(columns=CRM_COLS)


def crm_contacted(company: str) -> bool:
    df = crm_load()
    return bool(len(df)) and company.strip().lower() in df["company"].astype(str).str.lower().tolist()


def crm_append(row: dict) -> pd.DataFrame:
    df = pd.concat([crm_load(), pd.DataFrame([row])], ignore_index=True)[CRM_COLS]
    os.makedirs(CACHE_DIR, exist_ok=True)
    df.to_csv(CRM_PATH, index=False)
    return df


def slack_post(text: str) -> tuple[bool, str]:
    url = cfg("SLACK_WEBHOOK_URL")
    if not url:
        return False, "SLACK_WEBHOOK_URL not set"
    try:
        r = httpx.post(url, json={"text": text}, timeout=10)
        return r.status_code == 200, f"Slack HTTP {r.status_code}"
    except Exception as e:
        return False, f"Slack error: {type(e).__name__}"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")
