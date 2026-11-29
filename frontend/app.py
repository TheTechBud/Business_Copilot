"""
app.py — Business Intelligence Copilot — Home Page

This is the Streamlit entry point. Run with:
    python -m streamlit run frontend/app.py

Navigation to other pages is handled by the pages/ directory convention.
"""

import sys
import pathlib

# Make frontend/lib importable when running from project root
_HERE = pathlib.Path(__file__).parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import streamlit as st
from lib import api_client, labels

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Business Intelligence Copilot",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Header ───────────────────────────────────────────────────────────────────
st.title("🏦 Business Intelligence Copilot")
st.markdown(
    "An end-to-end analytics platform built on a **Czech retail banking dataset** "
    "(1993–1998). Explore customer behaviour, loan risk, and ask the AI Copilot "
    "natural-language questions about the data."
)
labels.show_limit_note()

st.divider()

# ── Backend health ───────────────────────────────────────────────────────────
st.subheader("🔌 Backend Status")
col_live, col_ready, col_copilot = st.columns(3)

with col_live:
    try:
        h = api_client.get_health()
        st.success(f"✅ **API:** {h.get('status', 'ok').upper()}")
    except RuntimeError as exc:
        st.error(f"❌ **API offline** — {exc}")

with col_ready:
    try:
        r = api_client.get_readiness()
        db_val = r.get("database")
        if isinstance(db_val, dict):
            db_ok = db_val.get("status") == "ok"
        else:
            db_ok = (db_val == "ok")
        icon = "✅" if db_ok else "⚠️"
        st.success(f"{icon} **Database:** {'Connected' if db_ok else 'Degraded'}")
    except RuntimeError as exc:
        st.warning(f"⚠️ Readiness check failed: {exc}")

with col_copilot:
    try:
        cs = api_client.get_copilot_status()
        mode = cs.get("active_mode") or cs.get("mode") or "templates"
        st.info(f"🤖 **Copilot mode:** {mode}")
    except RuntimeError:
        st.info("🤖 **Copilot:** template mode")

st.divider()

# ── Project architecture overview ────────────────────────────────────────────
st.subheader("🗺️ Project Architecture")

st.markdown("""
```
Raw CSV Data (Berka dataset, ~1 M rows)
        │
        ▼
  PostgreSQL  ──  raw → staging → analytics (star schema) → ml
        │
        ▼
  FastAPI Backend  (read-only credentials, structured JSON, request IDs)
        │
        ▼
  Streamlit Frontend  (this app — no DB access, API_BASE_URL only)
        │
        ▼
  AI Copilot  (intent routing → deterministic SQL → optional LLM enrichment)
```
""")

col_a, col_b, col_c = st.columns(3)
with col_a:
    st.markdown("### 📊 Dashboard")
    st.markdown("KPIs, time-series trends, category mix, regional breakdown.")
    st.page_link("pages/1_Dashboard.py", label="Open Dashboard →")

with col_b:
    st.markdown("### 👥 Customers")
    st.markdown("Account search, RFM segments, transaction ledger.")
    st.page_link("pages/2_Customers.py", label="Open Customers →")

with col_c:
    st.markdown("### 💳 Loan Risk")
    st.markdown("Risk-band validation, loan details, association factors.")
    st.page_link("pages/3_Loan_Risk.py", label="Open Loan Risk →")

col_d, _, _ = st.columns(3)
with col_d:
    st.markdown("### 🤖 AI Copilot")
    st.markdown("Ask natural-language questions about the banking data.")
    st.page_link("pages/4_Copilot.py", label="Open Copilot →")

st.divider()

# ── About ────────────────────────────────────────────────────────────────────
with st.expander("📋 About this project"):
    st.markdown("""
**Dataset:** Berka (PKDD '99) — 4,500 accounts, 682 loans, 1 M+ transactions.  
**Purpose:** End-to-end portfolio project demonstrating data engineering, statistical analysis,
machine learning, API design, and AI-assisted analytics.

**Tech stack:**
| Layer | Technology |
|-------|-----------|
| Storage | PostgreSQL (star schema + ML schema) |
| Pipeline | Python + psycopg3 + pandas |
| Stats | scipy, pingouin, numpy |
| Segmentation | RFM (pandas + SQL, 100% parity verified) |
| Backend API | FastAPI + SQLAlchemy 2.0 |
| Frontend | Streamlit + Plotly |
| Copilot | Intent routing + deterministic SQL + optional Ollama LLM |

**Security:** Application roles (`api_reader`, `copilot_reader`) have SELECT-only access
on `analytics.*` and `ml.*` schemas. The `postgres` superuser is never used by the app.
    """)
