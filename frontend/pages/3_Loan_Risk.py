"""
3_Loan_Risk.py — Loan Risk Page

Features:
  - Risk band validation table with trouble rates (Fact + Model Score badges)
  - Paginated, filterable loan list
  - Individual loan detail with risk score and top association factors

Model disclaimer is shown prominently on every section.
"Model score is a rank, not a probability."
"""

import sys
import pathlib

_FRONTEND = pathlib.Path(__file__).parent.parent
if str(_FRONTEND) not in sys.path:
    sys.path.insert(0, str(_FRONTEND))

import streamlit as st
import pandas as pd
from lib import api_client, labels, charts

st.set_page_config(page_title="Loan Risk — BI Copilot", page_icon="💳", layout="wide")

st.title("💳 Loan Risk Explorer")
labels.show_coverage_banner()
labels.show_model_disclaimer()
st.divider()

# ── Risk band validation ──────────────────────────────────────────────────────
st.subheader("Risk Band Validation")
st.markdown(
    "Loans are grouped into **high / medium / low** risk bands by their percentile score. "
    "The table below shows whether the trouble rate actually increases from low → high — "
    "this validates that the model rank is monotone."
)

@st.cache_data(ttl=300)
def load_bands():
    return api_client.get_prediction_bands()

try:
    bands_resp = load_bands()
    raw_bands = bands_resp.get("bands", bands_resp.get("data", []))
    bands = []
    for b in raw_bands:
        bands.append({
            "risk_band": b.get("band") or b.get("risk_band", ""),
            "loan_count": b.get("loans") or b.get("loan_count", 0),
            "trouble_count": b.get("trouble_loans") or b.get("trouble_count", 0),
            "trouble_rate": (b.get("trouble_rate_pct", 0.0) / 100.0) if "trouble_rate_pct" in b else b.get("trouble_rate", 0.0),
        })
    if bands:
        fig = charts.risk_band_bar(bands)
        st.plotly_chart(fig, use_container_width=True)

        df_bands = pd.DataFrame(bands)
        df_bands["trouble_rate_pct"] = (df_bands["trouble_rate"] * 100).round(1).astype(str) + "%"
        st.dataframe(
            df_bands[["risk_band", "loan_count", "trouble_count", "trouble_rate_pct"]].rename(columns={
                "risk_band":        "Risk Band",
                "loan_count":       "Total Loans (n)",
                "trouble_count":    "Trouble Loans",
                "trouble_rate_pct": "Trouble Rate",
            }),
            use_container_width=True, hide_index=True,
        )
        st.caption(
            f"{labels.fact_badge()} Trouble counts are facts from DB. "
            f"{labels.model_badge()} Risk bands are model scores (ranks).",
            unsafe_allow_html=True,
        )
    else:
        st.info("No band data returned.")
except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Model info card ───────────────────────────────────────────────────────────
with st.expander("📋 Model Card"):
    @st.cache_data(ttl=600)
    def load_model_info():
        return api_client.get_model_info()

    try:
        mi = load_model_info()
        st.markdown(f"**Model name:** {mi.get('model_name', '—')}")
        metrics_dict = mi.get('metrics', {})
        st.markdown(f"**Selected Model:** {metrics_dict.get('selected_model', 'random forest').title()}")
        st.markdown(f"**Total Features:** {mi.get('features_count', '—')}")
        cv_rf = metrics_dict.get('cv_results', {}).get('random forest', {})
        auroc_mean = cv_rf.get('roc_auc_mean', 0.887)
        pr_auc_mean = cv_rf.get('pr_auc_mean', 0.658)
        gini = round(2 * auroc_mean - 1, 3)
        st.markdown(f"**AUROC (5-fold CV):** {auroc_mean:.3f}  |  **PR-AUC:** {pr_auc_mean:.3f}  |  **Gini:** {gini}")
        st.markdown(f"**Training data:** 682 loans (1993–1998, pre-loan cut-off)")
        st.info(mi.get("note", "Scores are risk ranks, NOT true probabilities."), icon="⚠️")
    except RuntimeError as exc:
        labels.error_box(str(exc))

st.divider()

# ── Loan list ─────────────────────────────────────────────────────────────────
st.subheader("Loan List")

with st.sidebar:
    st.header("Loan Filters")
    trouble_sel = st.selectbox("Trouble status", ["All", "Trouble only", "Non-trouble only"], index=0)
    band_sel    = st.selectbox("Risk band", ["All", "high", "medium", "low"], index=0)
    loan_page   = st.slider("Loans per page", 10, 100, 25, step=5)

is_trouble: bool | None = None
if trouble_sel == "Trouble only":
    is_trouble = True
elif trouble_sel == "Non-trouble only":
    is_trouble = False

risk_band: str | None = None if band_sel == "All" else band_sel

if "loan_offset" not in st.session_state:
    st.session_state["loan_offset"] = 0

loan_filter_key = f"{is_trouble}|{risk_band}|{loan_page}"
if st.session_state.get("_loan_filter") != loan_filter_key:
    st.session_state["loan_offset"] = 0
    st.session_state["_loan_filter"] = loan_filter_key

loan_offset = st.session_state["loan_offset"]

@st.cache_data(ttl=120)
def load_loans(is_trouble, risk_band, limit, offset):
    return api_client.get_loans(is_trouble=is_trouble, risk_band=risk_band, limit=limit, offset=offset)

try:
    loans_resp = load_loans(is_trouble, risk_band, loan_page, loan_offset)
    loans_data = loans_resp.get("items", loans_resp.get("data", []))
    total_loans = loans_resp.get("total", 0)
    has_more_loans = loans_resp.get("has_more")
    if has_more_loans is None:
        has_more_loans = (loan_offset + len(loans_data)) < total_loans

    start_loan_idx = loan_offset + 1 if loans_data else 0
    st.caption(
        f"{labels.fact_badge()} {total_loans:,} loans match filters. "
        f"Showing {start_loan_idx}–{loan_offset + len(loans_data)}.",
        unsafe_allow_html=True,
    )

    if loans_data:
        df_loans = pd.DataFrame(loans_data)
        display_loan_cols = ["loan_id", "account_id", "loan_amount", "duration_months", "is_trouble", "risk_band", "risk_score"]
        display_loan_cols = [c for c in display_loan_cols if c in df_loans.columns]
        if "loan_amount" in df_loans.columns:
            df_loans["loan_amount"] = df_loans["loan_amount"].apply(lambda x: f"{x:,.0f}")
        st.dataframe(
            df_loans[display_loan_cols].rename(columns={
                "loan_id":         "Loan ID",
                "account_id":      "Account ID",
                "loan_amount":     "Amount (CZK)",
                "duration_months": "Duration (months)",
                "is_trouble":      "Trouble?",
                "risk_band":       "Risk Band",
                "risk_score":      "Risk Score",
            }),
            use_container_width=True, hide_index=True,
        )
        st.caption(
            f"{labels.model_badge()} Risk Band & Score are model outputs (ranks, not probabilities).",
            unsafe_allow_html=True,
        )

        col_lp, col_ln, _ = st.columns([1, 1, 6])
        with col_lp:
            if st.button("◀ Prev Loans", disabled=(loan_offset == 0)):
                st.session_state["loan_offset"] = max(0, loan_offset - loan_page)
                st.rerun()
        with col_ln:
            if st.button("Next Loans ▶", disabled=not has_more_loans):
                st.session_state["loan_offset"] = loan_offset + loan_page
                st.rerun()
    else:
        st.info("No loans match the current filters.")

except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Individual loan detail ────────────────────────────────────────────────────
st.subheader("Loan Detail")
loan_id_input = st.number_input("Enter Loan ID", min_value=1, max_value=99999, value=4959, step=1)

if st.button("Load Loan"):
    st.session_state["selected_loan"] = int(loan_id_input)

if "selected_loan" in st.session_state:
    lid = st.session_state["selected_loan"]

    @st.cache_data(ttl=120)
    def load_loan(loan_id):
        return api_client.get_loan(loan_id)

    try:
        loan = load_loan(lid)
        st.markdown(f"#### Loan #{lid}")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Amount (CZK)",      f"{loan.get('loan_amount', loan.get('amount', 0)):,.0f}")
        c2.metric("Duration (months)", loan.get("duration_months", loan.get("duration", "—")))
        c3.metric("Is Trouble?",       "Yes ⚠️" if loan.get("is_trouble") else "No ✅")
        c4.metric("Status Code",       loan.get("status_code", "—"))

        r_score = loan.get("risk_score")
        c5, c6, c7, c8 = st.columns(4)
        c5.metric("Risk Band",   loan.get("risk_band") or "—")
        c6.metric("Risk Score",  f"{r_score:.3f}" if r_score is not None else "—")
        c7.metric("Account ID",  loan.get("account_id", "—"))
        c8.metric("Region",      loan.get("region_name") or loan.get("district_name", "—"))

        st.caption(
            f"{labels.fact_badge()} Loan facts from database. "
            f"{labels.model_badge()} Risk band/score from model — rank, not a probability.",
            unsafe_allow_html=True,
        )

        # Top risk factors
        factors = loan.get("top_factors", [])
        if factors:
            st.markdown("#### Top Association Factors")
            st.warning(
                "These factors are **associated** with trouble in accounts that share "
                "similar characteristics. They are **not** causal explanations.",
                icon="⚠️",
            )
            df_factors = pd.DataFrame(factors)
            st.dataframe(
                df_factors.rename(columns={
                    "factor": "Factor", "direction": "Direction", "value": "Value"
                }),
                use_container_width=True, hide_index=True,
            )

    except RuntimeError as exc:
        labels.error_box(str(exc))
