"""
loan_statistics.py - the statistical tests behind the project (spec section 9).

Every test states: null hypothesis, alternative, test used, assumptions, statistic, p-value (raw and Holm-adjusted),
an effect size, and limits. The script prints FACTS (what the numbers are). The interpretation is yours to write: the
generated report has a space for it, because "why" needs the business context, not just a p-value.

Why Holm adjustment: we run several tests on the same data. Each at the 5% level would give extra false alarms, so the
adjusted p-values are the ones to read. Why mostly rank tests: loan amounts and balances are skewed, not normal.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SEED = 42
ALPHA = 0.05
N_PERMUTATIONS = 10_000
N_BOOTSTRAP = 5_000


# ---------------------------------------------------------------- small, testable helpers
def wilson_ci(successes: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson score interval for a proportion (better than the normal approximation for small counts)."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (float(centre - half), float(centre + half))


def cliffs_delta(u_statistic: float, n1: int, n2: int) -> float:
    """From Mann-Whitney U of sample 1: +1 = sample 1 always larger, -1 = always smaller, 0 = no tendency."""
    return 2.0 * u_statistic / (n1 * n2) - 1.0


def holm_adjust(p_values) -> list[float]:
    """Holm step-down adjustment (controls the chance of any false alarm across all tests)."""
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    adjusted = np.empty_like(p)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, (len(p) - rank) * p[index])
        adjusted[index] = min(1.0, running)
    return adjusted.tolist()


def bootstrap_median_diff(a, b, n_boot: int = N_BOOTSTRAP, seed: int = SEED) -> tuple[float, float, float]:
    """Median(a) - median(b) with a 95% bootstrap percentile interval."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    diffs = np.median(rng.choice(a, (n_boot, len(a))), axis=1) - np.median(rng.choice(b, (n_boot, len(b))), axis=1)
    return float(np.median(a) - np.median(b)), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def _chi2_statistic(codes: np.ndarray, y: np.ndarray, n_groups: int) -> float:
    observed = np.bincount(codes * 2 + y, minlength=n_groups * 2).reshape(n_groups, 2).astype(float)
    expected = observed.sum(1, keepdims=True) * observed.sum(0, keepdims=True) / observed.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.nansum((observed - expected) ** 2 / expected))


def permutation_chi2_p(codes, y, n_groups: int, n_perm: int = N_PERMUTATIONS, seed: int = SEED) -> float:
    """p-value by shuffling the outcome: needs no 'expected counts >= 5' assumption."""
    rng = np.random.default_rng(seed)
    codes, y = np.asarray(codes, int), np.asarray(y, int)
    actual = _chi2_statistic(codes, y, n_groups)
    hits = sum(_chi2_statistic(codes, rng.permutation(y), n_groups) >= actual - 1e-12 for _ in range(n_perm))
    return float((hits + 1) / (n_perm + 1))


# ---------------------------------------------------------------- the tests
def _mann_whitney(name, hypothesis, a, b, label_a, label_b):
    a, b = pd.Series(a).dropna().to_numpy(float), pd.Series(b).dropna().to_numpy(float)
    u, p = stats.mannwhitneyu(a, b, alternative="two-sided", method="auto")
    diff, lo, hi = bootstrap_median_diff(a, b)
    return {
        "id": name, "question": hypothesis["question"], "h0": hypothesis["h0"], "h1": hypothesis["h1"],
        "test": "Mann-Whitney U (two-sided)", "assumptions": hypothesis["assumptions"],
        "statistic": f"U = {u:,.0f}", "p_raw": float(p),
        "effect": f"Cliff's delta = {cliffs_delta(u, len(a), len(b)):+.2f}; median {label_a} {np.median(a):,.0f} vs "
                  f"{label_b} {np.median(b):,.0f}; difference {diff:+,.0f} (95% bootstrap CI {lo:+,.0f} to {hi:+,.0f})",
        "limits": hypothesis["limits"], "n": f"{len(a)} vs {len(b)}",
    }


def run_statistics(features: pd.DataFrame, activity: pd.DataFrame, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    trouble = features[features["is_trouble"] == 1]
    fine = features[features["is_trouble"] == 0]
    results = []

    # S1. descriptive: overall trouble rate with a confidence interval
    k, n = int(features["is_trouble"].sum()), len(features)
    lo, hi = wilson_ci(k, n)
    base_rate = {"trouble": k, "loans": n, "rate": k / n, "ci_low": lo, "ci_high": hi}

    # S2. loan amount
    results.append(_mann_whitney(
        "S2", {"question": "Are loans that end in trouble larger than the others?",
               "h0": "Loan amounts of trouble and non-trouble loans come from the same distribution.",
               "h1": "The distributions differ.",
               "assumptions": "Independent loans (one per account); no normality needed.",
               "limits": "Loan amount is tied to duration and payment; a difference here is not a separate effect."},
        trouble["loan_amount"], fine["loan_amount"], "trouble", "other"))

    # S3. lowest balance before the loan
    results.append(_mann_whitney(
        "S3", {"question": "Did borrowers who later got into trouble have a lower lowest-balance in the 180 days before the loan?",
               "h0": "The lowest pre-loan balance has the same distribution in both groups.",
               "h1": "The distributions differ.",
               "assumptions": "Independent loans; loans with no history in the window are dropped.",
               "limits": "Association only. Balance may reflect income, saving habits or an existing overdraft."},
        trouble["min_balance_180"], fine["min_balance_180"], "trouble", "other"))

    # S4. region vs trouble
    regions = features["region"].astype(str)
    names = sorted(regions.unique())
    codes = regions.map({r: i for i, r in enumerate(names)}).to_numpy()
    table = pd.crosstab(regions, features["is_trouble"]).reindex(names)
    chi2, p_chi, dof, expected = stats.chi2_contingency(table.to_numpy(), correction=False)
    p_perm = permutation_chi2_p(codes, features["is_trouble"].to_numpy(), len(names))
    results.append({
        "id": "S4", "question": "Does the share of trouble loans differ between regions?",
        "h0": "Trouble is independent of region.", "h1": "Trouble rates differ between at least two regions.",
        "test": f"Chi-square test of independence ({len(names)} regions x 2) and a permutation p-value ({N_PERMUTATIONS:,} shuffles)",
        "assumptions": f"Independent loans; chi-square wants expected counts >= 5 (smallest here: {expected.min():.1f}); the permutation p does not.",
        "statistic": f"chi2 = {chi2:.2f}, dof = {dof}", "p_raw": float(p_perm),
        "effect": f"Cramer's V = {np.sqrt(chi2 / (n * min(len(names) - 1, 1))):.2f}; chi-square p = {p_chi:.3f}, permutation p = {p_perm:.3f}",
        "limits": "Small counts per region (as few as 57 loans) and no adjustment for loan size or year. We do not test region pairs.",
        "n": f"{n} loans",
    })
    region_rates = table.rename(columns={0: "fine", 1: "trouble"})
    region_rates["loans"] = region_rates.sum(axis=1)
    region_rates["rate"] = region_rates["trouble"] / region_rates["loans"]
    ci = [wilson_ci(int(t), int(m)) for t, m in zip(region_rates["trouble"], region_rates["loans"])]
    region_rates["ci_low"], region_rates["ci_high"] = zip(*ci)

    # S5. duration vs trouble
    durations = features["duration_months"].astype(int)
    dur_names = sorted(durations.unique())
    dur_codes = durations.map({d: i for i, d in enumerate(dur_names)}).to_numpy()
    dur_table = pd.crosstab(durations, features["is_trouble"]).reindex(dur_names)
    chi2_d, p_chi_d, dof_d, exp_d = stats.chi2_contingency(dur_table.to_numpy(), correction=False)
    p_perm_d = permutation_chi2_p(dur_codes, features["is_trouble"].to_numpy(), len(dur_names))
    results.append({
        "id": "S5", "question": "Does the share of trouble loans differ by loan duration?",
        "h0": "Trouble is independent of duration.", "h1": "Trouble rates differ between durations.",
        "test": "Chi-square test of independence and a permutation p-value",
        "assumptions": f"Independent loans; smallest expected count {exp_d.min():.1f}, so the permutation p is the one to trust.",
        "statistic": f"chi2 = {chi2_d:.2f}, dof = {dof_d}", "p_raw": float(p_perm_d),
        "effect": f"chi-square p = {p_chi_d:.3f}, permutation p = {p_perm_d:.3f}",
        "limits": "Longer loans are larger, so duration and amount are entangled.", "n": f"{n} loans",
    })
    dur_rates = dur_table.rename(columns={0: "fine", 1: "trouble"})
    dur_rates["loans"] = dur_rates.sum(axis=1)
    dur_rates["rate"] = dur_rates["trouble"] / dur_rates["loans"]

    # S6. regional differences in activity
    groups = [g["customer_txns_1998"].to_numpy(float) for _, g in activity.groupby("region")]
    h, p_kw = stats.kruskal(*groups)
    total = int(sum(len(g) for g in groups))
    eps = (h - len(groups) + 1) / (total - len(groups))
    results.append({
        "id": "S6", "question": "Do regions differ in customer activity (customer-initiated transactions per account in 1998)?",
        "h0": "Activity per account has the same distribution in every region.", "h1": "At least one region differs.",
        "test": "Kruskal-Wallis H test", "assumptions": "Independent accounts; similar-shaped distributions for a clean reading as a median shift.",
        "statistic": f"H = {h:.2f}, dof = {len(groups) - 1}", "p_raw": float(p_kw),
        "effect": f"epsilon-squared = {max(eps, 0):.4f} (0 = none, 1 = regions explain everything); medians "
                  f"{min(np.median(g) for g in groups):.0f} to {max(np.median(g) for g in groups):.0f}",
        "limits": "A significant p with a tiny effect size would still be unimportant in practice.", "n": f"{total} accounts",
    })

    # Holm adjustment across S2-S6
    adjusted = holm_adjust([r["p_raw"] for r in results])
    for r, p_adj in zip(results, adjusted):
        r["p_holm"] = p_adj
        r["verdict"] = (f"p (Holm) {p_adj:.3g} < {ALPHA}: the data are unlikely under H0"
                        if p_adj < ALPHA else f"p (Holm) {p_adj:.3g} >= {ALPHA}: no clear evidence against H0")

    # EDA: correlations and outliers
    numeric = features[["loan_amount", "duration_months", "monthly_payment", "owner_age_at_loan", "account_age_days",
                        "avg_salary", "avg_balance_180", "min_balance_180", "n_customer_txn_90", "credit_customer_90",
                        "penalty_events_before", "payment_to_monthly_credit", "is_trouble"]]
    corr = numeric.corr(method="spearman")
    outliers = {}
    for column in ("loan_amount", "min_balance_180"):
        values = features[column].dropna()
        q1, q3 = values.quantile([0.25, 0.75])
        fence_lo, fence_hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        outliers[column] = {"below": int((values < fence_lo).sum()), "above": int((values > fence_hi).sum()),
                            "fence_low": float(fence_lo), "fence_high": float(fence_hi)}

    table_out = pd.DataFrame([{k: r[k] for k in ("id", "question", "test", "statistic", "p_raw", "p_holm", "effect", "n")} for r in results])
    table_out.to_csv(out_dir / "hypothesis_tests.csv", index=False)
    region_rates.round(4).to_csv(out_dir / "trouble_rate_by_region.csv")
    dur_rates.round(4).to_csv(out_dir / "trouble_rate_by_duration.csv")
    corr.round(3).to_csv(out_dir / "spearman_correlations.csv")
    _plots(out_dir, features, region_rates, dur_rates, corr, base_rate)
    _report(out_dir, results, base_rate, region_rates, dur_rates, outliers)
    return {"results": results, "base_rate": base_rate, "region_rates": region_rates, "duration_rates": dur_rates,
            "correlations": corr, "outliers": outliers}


# ---------------------------------------------------------------- figures and the generated report
def _plots(out_dir, features, region_rates, dur_rates, corr, base_rate):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, column, title in ((axes[0], "loan_amount", "Loan amount"), (axes[1], "min_balance_180", "Lowest balance, 180 days before loan")):
        data = [features.loc[features["is_trouble"] == 0, column].dropna(), features.loc[features["is_trouble"] == 1, column].dropna()]
        ax.boxplot(data, tick_labels=["no trouble", "trouble"], showfliers=True)
        ax.set(title=title)
    fig.tight_layout()
    fig.savefig(out_dir / "boxplots_by_outcome.png", dpi=130)
    plt.close(fig)

    ordered = region_rates.sort_values("rate")
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.errorbar(ordered["rate"] * 100, range(len(ordered)),
                xerr=[(ordered["rate"] - ordered["ci_low"]) * 100, (ordered["ci_high"] - ordered["rate"]) * 100],
                fmt="o", color="#2f6f9f", capsize=3)
    ax.axvline(base_rate["rate"] * 100, ls="--", color="grey", label=f"overall {base_rate['rate']:.1%}")
    ax.set(yticks=range(len(ordered)), yticklabels=[f"{r} (n={int(n)})" for r, n in zip(ordered.index, ordered["loans"])],
           xlabel="% of loans in trouble (95% Wilson interval)", title="Trouble rate by region: the intervals overlap widely")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "trouble_rate_by_region.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 6.4))
    image = ax.imshow(corr.to_numpy(), vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set(xticks=range(len(corr)), yticks=range(len(corr)), title="Spearman correlations (right column = trouble)")
    ax.set_xticklabels(corr.columns, rotation=75, ha="right", fontsize=8)
    ax.set_yticklabels(corr.index, fontsize=8)
    fig.colorbar(image, ax=ax, shrink=0.8)
    fig.tight_layout()
    fig.savefig(out_dir / "correlations.png", dpi=130)
    plt.close(fig)


def _report(out_dir, results, base_rate, region_rates, dur_rates, outliers):
    lines = ["# Loan statistics (generated by src/run_statistics.py)", "",
             "Facts only. Fill in the *Your interpretation* lines yourself after you understand each test.", "",
             "## S1. How common is trouble?", "",
             f"- {base_rate['trouble']} of {base_rate['loans']} loans are in trouble: **{base_rate['rate']:.1%}** "
             f"(95% Wilson interval {base_rate['ci_low']:.1%} to {base_rate['ci_high']:.1%}).", "",
             "- Your interpretation: ", ""]
    for r in results:
        lines += [f"## {r['id']}. {r['question']}", "",
                  f"- **H0:** {r['h0']}", f"- **H1:** {r['h1']}", f"- **Test:** {r['test']}",
                  f"- **Assumptions:** {r['assumptions']}", f"- **Sample:** {r['n']}",
                  f"- **Statistic:** {r['statistic']}", f"- **p-value:** raw {r['p_raw']:.4g}, Holm-adjusted {r['p_holm']:.4g}",
                  f"- **Effect size:** {r['effect']}", f"- **Reading the numbers:** {r['verdict']}",
                  f"- **Limits:** {r['limits']}", "- Your interpretation: ", ""]
    lines += ["## Trouble rate by region", "", _table(region_rates), "",
              "## Trouble rate by duration", "", _table(dur_rates), "",
              "## Outliers (1.5 x IQR rule; nothing was removed)", ""]
    for column, o in outliers.items():
        lines.append(f"- {column}: {o['below']} below {o['fence_low']:,.0f}, {o['above']} above {o['fence_high']:,.0f}")
    lines += ["", "Why nothing was removed: these are real loans and real balances, not entry errors. The models are rank-based or tree-based.", ""]
    (out_dir / "loan_statistics.md").write_text("\n".join(lines), encoding="utf-8")


def _table(frame: pd.DataFrame) -> str:
    """Markdown table when 'tabulate' is installed, otherwise a fenced plain-text table."""
    shown = frame.assign(rate=(frame["rate"] * 100).round(1))
    if _has_tabulate():
        return shown.round(3).to_markdown()
    return "```\n" + shown.round(3).to_string() + "\n```"


def _has_tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False
