"""
charts.py — Reusable chart builders for the Business Copilot frontend.

All charts accept plain Python dicts/lists (the JSON the API returns) and
return Plotly figures that callers can pass to st.plotly_chart().
Plotly is used because it ships with Streamlit and needs no extra install.
"""

from __future__ import annotations

from typing import Any

import plotly.express as px
import plotly.graph_objects as go


# ── Colour palette ──────────────────────────────────────────────────────────
_BLUE   = "#1565C0"
_ORANGE = "#E65100"
_GREEN  = "#2E7D32"
_GREY   = "#757575"

_SEGMENT_COLOURS = {
    "champions":      "#1565C0",
    "loyal":          "#2196F3",
    "potential":      "#64B5F6",
    "low_engagement": "#90CAF9",
    "dormant":        "#CFD8DC",
}

_BAND_COLOURS = {
    "high":   "#B71C1C",
    "medium": "#F57F17",
    "low":    "#2E7D32",
}


# ── Time-series ──────────────────────────────────────────────────────────────

def timeseries_chart(rows: list[dict[str, Any]]) -> go.Figure:
    """
    Dual-axis line chart: net_flow (left axis) and fee_income (right axis).
    rows: list of {period, net_flow, fee_income, tx_count}
    """
    periods    = [r["period"]    for r in rows]
    net_flow   = [r["net_flow"]  for r in rows]
    fee_income = [r["fee_income"] for r in rows]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=periods, y=net_flow,
        name="Net Flow (CZK)",
        line=dict(color=_BLUE, width=2),
        yaxis="y1",
    ))
    fig.add_trace(go.Scatter(
        x=periods, y=fee_income,
        name="Fee Income (CZK)",
        line=dict(color=_ORANGE, width=2, dash="dot"),
        yaxis="y2",
    ))
    fig.update_layout(
        title="Net Flow & Fee Income Over Time",
        xaxis=dict(title="Period"),
        yaxis=dict(title="Net Flow (CZK)", tickformat=",.0f"),
        yaxis2=dict(
            title="Fee Income (CZK)",
            overlaying="y",
            side="right",
            tickformat=",.0f",
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=60, b=40),
        hovermode="x unified",
    )
    return fig


# ── Category bar chart ──────────────────────────────────────────────────────

def category_bar(rows: list[dict[str, Any]]) -> go.Figure:
    """
    Horizontal bar chart of transaction volume by category.
    rows: list of {category, tx_count, total_amount}
    """
    # Sort by tx_count descending
    rows = sorted(rows, key=lambda r: r["tx_count"], reverse=True)
    categories = [r["category"]  for r in rows]
    counts     = [r["tx_count"]  for r in rows]

    fig = go.Figure(go.Bar(
        x=counts,
        y=categories,
        orientation="h",
        marker_color=_BLUE,
        text=[f"{c:,}" for c in counts],
        textposition="outside",
    ))
    fig.update_layout(
        title="Transaction Count by Category",
        xaxis=dict(title="# Transactions", tickformat=",.0f"),
        yaxis=dict(title=""),
        margin=dict(t=50, b=40, l=140),
    )
    return fig


# ── Regional table / bar ─────────────────────────────────────────────────────

def region_bar(rows: list[dict[str, Any]]) -> go.Figure:
    """
    Bar chart: net_flow per region. Colour encodes trouble rate.
    rows: list of {region, accounts, tx_count, net_flow, trouble_loans, total_loans, trouble_rate}
    """
    rows = sorted(rows, key=lambda r: r["net_flow"], reverse=True)
    regions   = [r["region"]   for r in rows]
    net_flows = [r["net_flow"] for r in rows]
    trouble   = [r.get("trouble_rate", 0) * 100 for r in rows]  # pct

    fig = go.Figure(go.Bar(
        x=regions,
        y=net_flows,
        marker=dict(
            color=trouble,
            colorscale="RdYlGn_r",
            colorbar=dict(title="Trouble rate (%)"),
            showscale=True,
        ),
        text=[f"{v:,.0f}" for v in net_flows],
        textposition="outside",
    ))
    fig.update_layout(
        title="Net Flow by Region (colour = trouble-loan rate)",
        xaxis=dict(title="Region"),
        yaxis=dict(title="Net Flow (CZK)", tickformat=",.0f"),
        margin=dict(t=60, b=50),
    )
    return fig


# ── Segment pie ──────────────────────────────────────────────────────────────

def segment_pie(segments: list[dict[str, Any]]) -> go.Figure:
    """
    Pie chart of RFM customer segments.
    segments: list of {segment, accounts, share_pct}
    """
    labels  = [s["segment"]   for s in segments]
    values  = [s["accounts"]  for s in segments]
    colours = [_SEGMENT_COLOURS.get(s["segment"], _GREY) for s in segments]

    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        marker=dict(colors=colours),
        textinfo="label+percent",
        hovertemplate="%{label}: %{value:,} accounts (%{percent})<extra></extra>",
    ))
    fig.update_layout(
        title="Customer Segments (RFM, 1998)",
        margin=dict(t=50),
    )
    return fig


# ── Risk band bar ────────────────────────────────────────────────────────────

def risk_band_bar(bands: list[dict[str, Any]]) -> go.Figure:
    """
    Bar chart showing trouble rate per risk band.
    bands: list of {risk_band, loan_count, trouble_count, trouble_rate}
    """
    order  = {"high": 0, "medium": 1, "low": 2}
    bands  = sorted(bands, key=lambda b: order.get(b["risk_band"], 9))
    labels = [b["risk_band"].title() for b in bands]
    rates  = [b["trouble_rate"] * 100 for b in bands]
    counts = [b["loan_count"] for b in bands]
    colours = [_BAND_COLOURS.get(b["risk_band"], _GREY) for b in bands]

    fig = go.Figure(go.Bar(
        x=labels,
        y=rates,
        marker_color=colours,
        text=[f"{r:.1f}% (n={c})" for r, c in zip(rates, counts)],
        textposition="outside",
    ))
    fig.update_layout(
        title="Trouble Rate by Risk Band",
        xaxis=dict(title="Risk Band"),
        yaxis=dict(title="Trouble Rate (%)", range=[0, max(rates) * 1.3]),
        margin=dict(t=60, b=40),
    )
    return fig


# ── Loan amount distribution ─────────────────────────────────────────────────

def loan_amount_hist(amounts: list[float], title: str = "Loan Amount Distribution") -> go.Figure:
    """Simple histogram of loan amounts."""
    fig = px.histogram(
        x=amounts, nbins=30,
        title=title,
        labels={"x": "Loan Amount (CZK)"},
        color_discrete_sequence=[_BLUE],
    )
    fig.update_layout(
        xaxis=dict(tickformat=",.0f"),
        yaxis=dict(title="# Loans"),
        margin=dict(t=60, b=40),
    )
    return fig
