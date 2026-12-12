"""Settings: Streamlit secrets first (cloud), then .env / environment (local)."""
import os

from dotenv import load_dotenv

load_dotenv()


def cfg(key: str, default: str = "") -> str:
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)


GEMINI_MODEL = cfg("GEMINI_MODEL", "gemini-3.5-flash")
FRESH_DAYS = 90

# Default ICP rubric (points add up to 100). Edit to match the product you sell.
RUBRIC = [
    ("Fresh funding round (last 90 days)", 30),
    ("B2B SaaS / B2B software", 20),
    ("Seed to Series B stage", 15),
    ("Hiring sales, growth or marketing roles", 20),
    ("India-based or selling in India", 15),
]
HOT, WARM = 70, 40

DEFAULT_SENDER = {
    "name": "Jeevan",
    "company": "TriggerSDR",
    "value_prop": "we help B2B SaaS teams turn fresh buying signals into verified, personalised outreach",
}

CACHE_DIR = os.path.join(os.path.dirname(__file__), "cache")
CRM_PATH = os.path.join(CACHE_DIR, "crm.csv")
