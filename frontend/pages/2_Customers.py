"""
2_Customers.py — Customer Explorer Page

Features:
  - Filter accounts by region, gender, has_loan
  - Paginated account list with RFM segment badges
  - Account detail view (demographics + segment)
  - Paginated transaction ledger with has_more indicator

No direct database access. All data from the FastAPI backend.
"""

import sys
import pathlib

_FRONTEND = pathlib.Path(__file__).parent.parent
if str(_FRONTEND) not in sys.path:
    sys.path.insert(0, str(_FRONTEND))

import streamlit as st
import pandas as pd
from lib import api_client, labels

st.set_page_config(page_title="Customers — BI Copilot", page_icon="👥", layout="wide")

st.title("👥 Customer Explorer")
labels.show_coverage_banner()
st.divider()

# ── Sidebar filters ──────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Filters")
    region_opts = [
        "", "Prague", "central Bohemia", "south Bohemia", "west Bohemia",
        "north Bohemia", "east Bohemia", "south Moravia", "north Moravia",
    ]
    region = st.selectbox("Region", region_opts, index=0)
    gender = st.selectbox("Gender", ["", "M", "F"], index=0)
    has_loan_sel = st.selectbox("Has Loan?", ["Any", "Yes", "No"], index=0)
    page_size = st.slider("Accounts per page", 10, 100, 25, step=5)

has_loan: bool | None = None
if has_loan_sel == "Yes":
    has_loan = True
elif has_loan_sel == "No":
    has_loan = False

# ── Pagination state ─────────────────────────────────────────────────────────
if "acct_offset" not in st.session_state:
    st.session_state["acct_offset"] = 0

# Reset offset when filters change
filter_key = f"{region}|{gender}|{has_loan}|{page_size}"
if st.session_state.get("_last_filter") != filter_key:
    st.session_state["acct_offset"] = 0
    st.session_state["_last_filter"] = filter_key

offset = st.session_state["acct_offset"]

# ── Account list ─────────────────────────────────────────────────────────────
st.subheader("Account List")

@st.cache_data(ttl=120)
def load_accounts(region, gender, has_loan, limit, offset):
    return api_client.get_accounts(
        region=region or None,
        gender=gender or None,
        has_loan=has_loan,
        limit=limit,
        offset=offset,
    )

try:
    acct_resp = load_accounts(region, gender, has_loan, page_size, offset)
    accounts  = acct_resp.get("items", acct_resp.get("data", []))
    total     = acct_resp.get("total", 0)
    has_more  = acct_resp.get("has_more")
    if has_more is None:
        has_more = (offset + len(accounts)) < total

    start_idx = offset + 1 if accounts else 0
    st.caption(
        f"{labels.fact_badge()} Showing {start_idx}–{offset + len(accounts)} "
        f"of {total:,} accounts.",
        unsafe_allow_html=True,
    )

    if accounts:
        df = pd.DataFrame(accounts)
        # Format for display
        display_cols = ["account_id", "district_name", "region_name", "owner_gender", "segment", "has_loan"]
        display_cols = [c for c in display_cols if c in df.columns]
        st.dataframe(
            df[display_cols].rename(columns={
                "account_id":    "Account ID",
                "district_name": "District",
                "region_name":   "Region",
                "owner_gender":  "Gender",
                "segment":       "RFM Segment",
                "has_loan":      "Has Loan?",
            }),
            use_container_width=True, hide_index=True,
        )

        # Pagination
        col_prev, col_next, _ = st.columns([1, 1, 6])
        with col_prev:
            if st.button("◀ Prev", disabled=(offset == 0)):
                st.session_state["acct_offset"] = max(0, offset - page_size)
                st.rerun()
        with col_next:
            if st.button("Next ▶", disabled=not has_more):
                st.session_state["acct_offset"] = offset + page_size
                st.rerun()
    else:
        st.info("No accounts match the current filters.")

except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Account detail ────────────────────────────────────────────────────────────
st.subheader("Account Detail")

account_id_input = st.number_input(
    "Enter Account ID", min_value=1, max_value=99999, value=1, step=1
)

if st.button("Load Account"):
    st.session_state["selected_account"] = int(account_id_input)
    st.session_state["txn_offset"] = 0

if "selected_account" in st.session_state:
    acct_id = st.session_state["selected_account"]

    @st.cache_data(ttl=120)
    def load_account(aid):
        return api_client.get_account(aid)

    try:
        acct = load_account(acct_id)
        st.markdown(f"#### Account #{acct_id}")
        col1, col2, col3 = st.columns(3)
        col1.metric("Region",      acct.get("region_name") or acct.get("district_name", "—"))
        col2.metric("Gender",      acct.get("owner_gender") or acct.get("gender", "—"))
        col3.metric("RFM Segment", acct.get("segment") or "—")

        loan_info = acct.get("loan") or {}
        has_loan_flag = bool(loan_info) or bool(acct.get("has_loan"))
        loan_status = loan_info.get("status_code") or acct.get("loan_status") or "—"
        loan_amt = loan_info.get("loan_amount") or acct.get("loan_amount")

        col4, col5, col6 = st.columns(3)
        col4.metric("Has Loan?",   "Yes" if has_loan_flag else "No")
        col5.metric("Loan Status", loan_status)
        col6.metric("Loan Amount (CZK)", f"{loan_amt:,.0f}" if loan_amt else "—")

        st.caption(
            f"{labels.fact_badge()} Account data from analytics schema. "
            "No 'latest balance' shown — intra-day transaction order is unknown.",
            unsafe_allow_html=True,
        )

    except RuntimeError as exc:
        labels.error_box(str(exc))

    # ── Transaction ledger ───────────────────────────────────────────────────
    st.markdown(f"#### Transactions for Account #{acct_id}")

    txn_page_size = 25
    if "txn_offset" not in st.session_state:
        st.session_state["txn_offset"] = 0

    @st.cache_data(ttl=120)
    def load_transactions(aid, limit, offset):
        return api_client.get_account_transactions(aid, limit=limit, offset=offset)

    try:
        txn_resp = load_transactions(acct_id, txn_page_size, st.session_state["txn_offset"])
        txns     = txn_resp.get("items", txn_resp.get("data", []))
        txn_more = txn_resp.get("has_more", False)
        txn_off  = st.session_state["txn_offset"]

        if txns:
            df_txn = pd.DataFrame(txns)
            display_txn = ["date", "direction", "category_name", "amount", "balance_after", "is_bank_generated"]
            display_txn = [c for c in display_txn if c in df_txn.columns]
            if "amount" in df_txn.columns:
                df_txn["amount"] = df_txn["amount"].apply(lambda x: f"{x:,.2f}" if x is not None else "")
            if "balance_after" in df_txn.columns:
                df_txn["balance_after"] = df_txn["balance_after"].apply(lambda x: f"{x:,.2f}" if x is not None else "—")

            st.dataframe(
                df_txn[display_txn].rename(columns={
                    "date": "Date",
                    "direction": "Direction",
                    "category_name": "Category",
                    "amount": "Amount (CZK)",
                    "balance_after": "Balance After (CZK)",
                    "is_bank_generated": "Bank Generated?",
                }),
                use_container_width=True, hide_index=True,
            )
            st.caption(
                f"{labels.fact_badge()} Showing {txn_off + 1}–{txn_off + len(txns)}. "
                f"{'More transactions available.' if txn_more else 'End of ledger.'}",
                unsafe_allow_html=True,
            )

            col_tp, col_tn, _ = st.columns([1, 1, 6])
            with col_tp:
                if st.button("◀ Prev Txns", disabled=(txn_off == 0)):
                    st.session_state["txn_offset"] = max(0, txn_off - txn_page_size)
                    st.rerun()
            with col_tn:
                if st.button("Next Txns ▶", disabled=not txn_more):
                    st.session_state["txn_offset"] = txn_off + txn_page_size
                    st.rerun()
        else:
            st.info("No transactions found for this account.")

    except RuntimeError as exc:
        labels.error_box(str(exc))
