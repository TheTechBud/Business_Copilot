"""
4_Copilot.py — AI Copilot Chat Page

Chat interface that sends natural-language questions to POST /copilot/query.
Displays:
  - Question / intent / mode
  - Answer with appropriate badge (Fact / Model Score / Recommendation)
  - limit_note (data-coverage caveat) from the API response
  - request_id for debugging

No database access. No hardcoded answers.
"""

import sys
import pathlib

_FRONTEND = pathlib.Path(__file__).parent.parent
if str(_FRONTEND) not in sys.path:
    sys.path.insert(0, str(_FRONTEND))

import streamlit as st
from lib import api_client, labels

st.set_page_config(page_title="Copilot — BI Copilot", page_icon="🤖", layout="wide")

st.title("🤖 AI Business Copilot")
labels.show_coverage_banner()
st.divider()

# ── Copilot status ────────────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def load_copilot_status():
    return api_client.get_copilot_status()

try:
    cs = load_copilot_status()
    mode = cs.get("active_mode") or cs.get("mode") or "templates"
    st.info(
        f"🤖 **Copilot engine:** {mode} mode — "
        "answers are grounded in SQL query results from the database.",
        icon=None,
    )
except RuntimeError:
    st.info("🤖 **Copilot engine:** template mode (status unavailable)")

st.divider()

# ── Chat history ──────────────────────────────────────────────────────────────
if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []


def _ask_and_append(q_text: str) -> None:
    q_clean = q_text.strip()
    if not q_clean:
        return
    with st.spinner("Thinking..."):
        try:
            resp = api_client.copilot_query(q_clean)
            st.session_state["chat_history"].append({
                "question": q_clean,
                "response": resp,
                "error":    None,
            })
        except RuntimeError as exc:
            st.session_state["chat_history"].append({
                "question": q_clean,
                "response": None,
                "error":    str(exc),
            })


# ── Example questions ─────────────────────────────────────────────────────────
st.subheader("💡 Example Questions")
example_questions = [
    "What is the total net flow for all time?",
    "How many loans are in trouble?",
    "What is the trouble rate for high-risk loans?",
    "Which region has the most accounts?",
    "What is the average loan amount?",
    "How many active accounts were there in 1998?",
    "What is the champion segment count?",
    "What are the top transaction categories?",
]

cols = st.columns(4)
for i, q in enumerate(example_questions):
    if cols[i % 4].button(q, key=f"eq_{i}"):
        _ask_and_append(q)
        st.rerun()

st.divider()

# ── Input box ─────────────────────────────────────────────────────────────────
st.subheader("Ask a Question")

with st.form("copilot_form", clear_on_submit=True):
    question = st.text_input(
        "Your question",
        value="",
        placeholder="e.g. What is the net flow in 1998?",
    )
    submitted = st.form_submit_button("Ask →")

if submitted and question.strip():
    _ask_and_append(question)
    st.rerun()

# ── Render chat history (newest first) ───────────────────────────────────────
if st.session_state["chat_history"]:
    st.subheader("Conversation")
    for entry in reversed(st.session_state["chat_history"]):
        with st.container(border=True):
            st.markdown(f"**❓ You:** {entry['question']}")

            if entry["error"]:
                labels.error_box(entry["error"])
                continue

            resp = entry["response"]
            intent      = resp.get("intent", "unknown")
            mode        = resp.get("mode", "unknown")
            data_source = resp.get("data_source")
            answer      = resp.get("answer", "No answer returned.")
            limit       = resp.get("limit_note", "")
            rid         = resp.get("request_id", "")

            # Badge selection based on intent type
            if intent in ("recommend_product", "recommend_action"):
                badge_html = labels.recommendation_badge()
            elif intent in (
                "model_score", "risk_band_validation", "loan_risk_detail",
                "segment_summary",
            ):
                badge_html = labels.model_badge()
            else:
                badge_html = labels.fact_badge()

            st.markdown(f"{badge_html} **Intent:** `{intent}` | **Mode:** `{mode}`", unsafe_allow_html=True)
            if data_source == "offline_cache":
                st.warning("Showing cached reference values — database unavailable")
            elif data_source == "error":
                st.error("Database query failed and no cached reference values are available.")
            st.markdown(f"**🤖 Copilot:** {answer}")

            if limit:
                st.caption(f"ℹ️ {limit}")
            if rid:
                st.caption(f"🔑 request_id: `{rid}`")

    # Clear history button
    if st.button("🗑️ Clear conversation"):
        st.session_state["chat_history"] = []
        st.rerun()

else:
    st.info("Ask a question above to get started. Try one of the examples!")

st.divider()
st.markdown(
    "**How it works:** Your question is classified into one of 15 intents by a "
    "rule-based router. A deterministic SQL template then retrieves the exact numbers "
    "from the database. If an LLM (Ollama) is available, it polishes the answer — "
    "but all numbers come from SQL, never from the LLM's memory. "
    "This prevents hallucinated statistics."
)
