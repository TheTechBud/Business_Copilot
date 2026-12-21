"""
labels.py — Badge helpers and standard disclaimers.

Every number displayed in the frontend must be tagged with one of:
  - Fact badge      : directly from a database query
  - Model Score     : produced by a statistical/ML model (rank, not probability)
  - Recommendation  : derived advice

Standard limit note is shown on every page.
"""

import os

import streamlit as st

# ── Colour tokens (Streamlit-compatible HTML) ────────────────────────────────
_BADGE_CSS = {
    "fact":           ("🔵", "#1565C0", "#E3F2FD"),   # blue
    "model":          ("🟠", "#E65100", "#FFF3E0"),   # orange
    "recommendation": ("🟢", "#2E7D32", "#E8F5E9"),   # green
    "warning":        ("🔴", "#B71C1C", "#FFEBEE"),   # red
}

_LIMIT_NOTE = (
    "**Data coverage:** One Czech retail bank, 1993–1998. "
    "'Latest month' means **December 1998**, not today. "
    "Statistics are associations, not causal claims."
)


def fact_badge(label: str = "Fact") -> str:
    """Return an inline HTML span for a Fact badge."""
    icon, fg, bg = _BADGE_CSS["fact"]
    return (
        f'<span style="background:{bg};color:{fg};border-radius:4px;'
        f'padding:1px 6px;font-size:0.75rem;font-weight:600;">'
        f'{icon} {label}</span>'
    )


def model_badge(label: str = "Model Score") -> str:
    """Return an inline HTML span for a Model Score badge."""
    icon, fg, bg = _BADGE_CSS["model"]
    return (
        f'<span style="background:{bg};color:{fg};border-radius:4px;'
        f'padding:1px 6px;font-size:0.75rem;font-weight:600;">'
        f'{icon} {label}</span>'
    )


def recommendation_badge(label: str = "Recommendation") -> str:
    """Return an inline HTML span for a Recommendation badge."""
    icon, fg, bg = _BADGE_CSS["recommendation"]
    return (
        f'<span style="background:{bg};color:{fg};border-radius:4px;'
        f'padding:1px 6px;font-size:0.75rem;font-weight:600;">'
        f'{icon} {label}</span>'
    )


def is_demo_data() -> bool:
    """Return True when the UI is configured to label synthetic demo data."""
    return os.getenv("DEMO_DATA", "").strip().lower() in {"1", "true", "yes"}


def show_demo_banner() -> None:
    """Display a prominent warning banner when running against synthetic demo data."""
    if is_demo_data():
        st.warning(
            "**DEMO DATA (synthetic):** Running on the tiny synthetic mini-Berka fixture "
            "(20 accounts, 6 loans, 340 transactions) — not the full real Berka dataset.",
            icon="🧪",
        )


def show_limit_note() -> None:
    """Render the standard data-coverage disclaimer as an info callout."""
    show_demo_banner()
    st.info(_LIMIT_NOTE, icon="ℹ️")


def show_model_disclaimer() -> None:
    """Render the model disclaimer on risk/prediction pages."""
    st.warning(
        "⚠️ **Model score is a rank, not a probability.** "
        "High risk means the account shares characteristics with accounts "
        "that experienced difficulties — this is an *association*, not a cause. "
        "Do not use this score as the sole basis for credit decisions.",
        icon=None,
    )


def show_coverage_banner() -> None:
    """Small horizontal coverage banner for the top of each page."""
    show_demo_banner()
    st.markdown(
        f"> {_LIMIT_NOTE}",
        unsafe_allow_html=False,
    )


def render_kpi(col, label: str, value: str, badge_html: str, help: str = "") -> None:
    """
    Render a labelled KPI inside a Streamlit column.
    value should already be formatted (e.g. '715,797').
    """
    col.markdown(f"{badge_html}", unsafe_allow_html=True)
    col.metric(label=label, value=value, help=help)


def error_box(message: str) -> None:
    """Display a friendly error message. Never show a stack trace."""
    st.error(f"⛔ {message}", icon=None)
