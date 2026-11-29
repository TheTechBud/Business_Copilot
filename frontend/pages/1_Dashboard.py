"""
1_Dashboard.py — Analytics Dashboard Page

Displays:
  - All-time and 1998 KPIs from /analytics/summary
  - Net flow & fee income time series from /analytics/timeseries
  - Transaction category mix from /analytics/categories
  - Regional breakdown table from /analytics/regions

All data fetched from the backend API — no direct DB access.
Every number is labelled with a Fact badge.
"""

import sys
import pathlib

_FRONTEND = pathlib.Path(__file__).parent.parent
if str(_FRONTEND) not in sys.path:
    sys.path.insert(0, str(_FRONTEND))

import streamlit as st
import pandas as pd
from lib import api_client, labels, charts

st.set_page_config(page_title="Dashboard — BI Copilot", page_icon="📊", layout="wide")

st.title("📊 Analytics Dashboard")
labels.show_coverage_banner()
st.divider()

# ── Summary KPIs ─────────────────────────────────────────────────────────────
st.subheader("Key Performance Indicators")
st.caption(f"{labels.fact_badge()} All numbers are facts from the database query.", unsafe_allow_html=True)

@st.cache_data(ttl=300)
def load_summary():
    all_time = api_client.get_analytics_summary()
    year_1998 = api_client.get_analytics_summary(year=1998)
    return {"all_time": all_time, "year_1998": year_1998}

try:
    summary = load_summary()
    alltime = summary.get("all_time", {})
    yr1998  = summary.get("year_1998", {})

    st.markdown("#### All-Time (1993–1998)")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Customer Transactions",  f"{alltime.get('customer_transactions', 0):,}")
    c2.metric("Net Flow (CZK)",         f"{alltime.get('net_flow', 0):,.2f}")
    c3.metric("Fee Income (CZK)",       f"{alltime.get('fee_income', 0):,.2f}")
    c4.metric("Total Loans",            f"{alltime.get('loans', 0):,}")
    c5.metric("Trouble Loans",          f"{alltime.get('loans_in_trouble', 0):,}")

    st.markdown("#### 1998 Snapshot")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Active Accounts",        f"{yr1998.get('active_accounts', 0):,}")
    c2.metric("Transactions",           f"{yr1998.get('customer_transactions', 0):,}")
    c3.metric("Txns / Active Acct",     f"{yr1998.get('txns_per_active_account', 0):.1f}")
    c4.metric("Net Flow (CZK)",         f"{yr1998.get('net_flow', 0):,.2f}")
    c5.metric("Fee Income (CZK)",       f"{yr1998.get('fee_income', 0):,.2f}")

except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Time series ───────────────────────────────────────────────────────────────
st.subheader("Net Flow & Fee Income Over Time")

@st.cache_data(ttl=300)
def load_timeseries(grain: str):
    net_data = api_client.get_analytics_timeseries(metric="net_flow", grain=grain).get("data", [])
    fee_data = api_client.get_analytics_timeseries(metric="fee_income", grain=grain).get("data", [])
    fee_map = {d["period"]: d["value"] for d in fee_data}
    combined = []
    for d in net_data:
        p = d["period"]
        combined.append({
            "period": p,
            "net_flow": d["value"],
            "fee_income": fee_map.get(p, 0.0)
        })
    return combined

grain_choice = st.radio(
    "Aggregation grain", ["month", "year"],
    horizontal=True, index=0,
)

try:
    rows = load_timeseries(grain_choice)
    if rows:
        fig = charts.timeseries_chart(rows)
        st.plotly_chart(fig, use_container_width=True)
        st.caption(
            f"{labels.fact_badge()} {len(rows)} data points — "
            "latest = December 1998, not today.",
            unsafe_allow_html=True,
        )
    else:
        st.info("No time-series data returned.")
except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Category mix ──────────────────────────────────────────────────────────────
st.subheader("Transaction Category Mix")

@st.cache_data(ttl=300)
def load_categories():
    return api_client.get_analytics_categories()

try:
    cat_data = load_categories()
    raw_cats = cat_data.get("categories", cat_data.get("data", []))
    cat_rows = []
    for c in raw_cats:
        cat_rows.append({
            "category": c.get("category_name") or c.get("category_code") or c.get("category", ""),
            "tx_count": c.get("transactions") or c.get("tx_count", 0),
            "total_amount": c.get("total_amount", 0.0),
        })
    if cat_rows:
        col_chart, col_table = st.columns([2, 1])
        with col_chart:
            fig = charts.category_bar(cat_rows)
            st.plotly_chart(fig, use_container_width=True)
        with col_table:
            df = pd.DataFrame(cat_rows)
            df["total_amount"] = df["total_amount"].apply(lambda x: f"{x:,.2f}")
            df["tx_count"]     = df["tx_count"].apply(lambda x: f"{x:,}")
            st.dataframe(
                df.rename(columns={
                    "category": "Category",
                    "tx_count": "# Transactions",
                    "total_amount": "Total Amount (CZK)",
                }),
                use_container_width=True, hide_index=True,
            )
        st.caption(f"{labels.fact_badge()} Category breakdown from all transactions.", unsafe_allow_html=True)
    else:
        st.info("No category data returned.")
except RuntimeError as exc:
    labels.error_box(str(exc))

st.divider()

# ── Regional breakdown ────────────────────────────────────────────────────────
st.subheader("Regional Breakdown")
st.caption(
    "Note (S4): Chi-square test found no statistically significant difference in "
    "trouble-loan rates across regions (p = 0.437). Region colours below encode trouble rate.",
    unsafe_allow_html=False,
)

@st.cache_data(ttl=300)
def load_regions():
    return api_client.get_analytics_regions()

try:
    reg_data = load_regions()
    raw_regs = reg_data.get("regions", reg_data.get("data", []))
    reg_rows = []
    for r in raw_regs:
        reg_rows.append({
            "region": r.get("region_name") or r.get("region", ""),
            "accounts": r.get("accounts", 0),
            "tx_count": r.get("customer_transactions") or r.get("tx_count", 0),
            "net_flow": r.get("net_flow", 0.0),
            "trouble_loans": r.get("amount_in_trouble") or r.get("trouble_loans", 0),
            "total_loans": r.get("loans") or r.get("total_loans", 0),
            "trouble_rate": (r.get("amount_in_trouble", 0) / r["loan_amount"]) if r.get("loan_amount") else 0.0,
        })
    if reg_rows:
        fig = charts.region_bar(reg_rows)
        st.plotly_chart(fig, use_container_width=True)

        df = pd.DataFrame(reg_rows)
        df["trouble_rate_pct"] = (df["trouble_rate"] * 100).round(1).astype(str) + "%"
        df["net_flow"] = df["net_flow"].apply(lambda x: f"{x:,.0f}")
        st.dataframe(
            df[["region", "accounts", "tx_count", "net_flow", "trouble_loans", "total_loans", "trouble_rate_pct"]].rename(columns={
                "region": "Region",
                "accounts": "Accounts",
                "tx_count": "# Transactions",
                "net_flow": "Net Flow (CZK)",
                "trouble_loans": "Trouble Amount / Loans",
                "total_loans": "Total Loans",
                "trouble_rate_pct": "Trouble Rate",
            }),
            use_container_width=True, hide_index=True,
        )
        st.caption(
            f"{labels.fact_badge()} n shown next to each regional rate. "
            "Association only — no causal inference.",
            unsafe_allow_html=True,
        )
    else:
        st.info("No regional data returned.")
except RuntimeError as exc:
    labels.error_box(str(exc))
