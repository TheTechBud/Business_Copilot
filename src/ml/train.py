"""
train.py - P1: which loans are likely to end in trouble (status B or D)?

What it does, in order
  1. builds leakage-safe features (features.py)
  2. compares models with repeated stratified cross-validation, against two baselines
  3. checks the chosen model again with a time-based split (train on earlier loans, test on 1997 loans)
  4. turns out-of-fold scores into a "review the riskiest 20%" rule and reports what that rule catches
  5. measures feature importance, fits the final model on all loans and explains every loan
Every number it prints is measured, none are assumed. The model is NOT production ready (see README.md Limitations and reports/ml/metrics.json).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve  # noqa: E402
from sklearn.model_selection import RepeatedStratifiedKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.tree import DecisionTreeClassifier  # noqa: E402

from ml.explain import top_factors  # noqa: E402
from ml.features import FEATURE_COLUMNS, LOAN_COLUMNS  # noqa: E402

SEED = 42
FLAG_FRACTION = 0.20          # "review the riskiest 20% of loans"
MEDIUM_FRACTION = 0.50        # riskiest 20% = high, next 30% = medium, rest = low
HOLDOUT_START, HOLDOUT_END = "1997-01-01", "1998-01-01"


def log(message: str = "") -> None:
    print(message, flush=True)


def _imputer():
    return SimpleImputer(strategy="median")


# Fixed, modest hyperparameters on purpose: with only ~76 positive loans a big search would overfit the validation.
MODELS = {
    "logistic regression": lambda: make_pipeline(_imputer(), StandardScaler(),
                                                 LogisticRegression(C=0.3, class_weight="balanced", max_iter=2000)),
    "decision tree": lambda: make_pipeline(_imputer(), DecisionTreeClassifier(
        max_depth=3, min_samples_leaf=10, class_weight="balanced", random_state=SEED)),
    "random forest": lambda: make_pipeline(_imputer(), RandomForestClassifier(
        n_estimators=300, min_samples_leaf=5, class_weight="balanced_subsample", random_state=SEED, n_jobs=1)),
    "gradient boosting": lambda: make_pipeline(_imputer(), GradientBoostingClassifier(
        n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=SEED)),
}
BASELINE_DUMMY = "baseline: always the base rate"
BASELINE_TERMS = "baseline: logistic regression, loan terms only"


def cross_validate(X, y, make_model, columns, repeats):
    """Return fold metrics and the out-of-fold score of every loan (averaged over the repeats)."""
    splitter = RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=SEED)
    aucs, aps = [], []
    total, count = np.zeros(len(y)), np.zeros(len(y))
    for train, test in splitter.split(X, y):
        model = make_model().fit(X.iloc[train][columns], y[train])
        score = model.predict_proba(X.iloc[test][columns])[:, 1]
        aucs.append(roc_auc_score(y[test], score))
        aps.append(average_precision_score(y[test], score))
        total[test] += score
        count[test] += 1
    summary = {"roc_auc_mean": float(np.mean(aucs)), "roc_auc_std": float(np.std(aucs)),
               "pr_auc_mean": float(np.mean(aps)), "pr_auc_std": float(np.std(aps)), "folds": len(aucs)}
    return summary, total / count


def flag_rule(y, score, fraction=FLAG_FRACTION):
    """Flag the riskiest `fraction` of loans and report what that catches (a confusion matrix + lift)."""
    k = int(round(fraction * len(y)))
    flagged = np.zeros(len(y), dtype=bool)
    flagged[np.argsort(-score, kind="stable")[:k]] = True
    tp, fp = int((flagged & (y == 1)).sum()), int((flagged & (y == 0)).sum())
    fn, tn = int((~flagged & (y == 1)).sum()), int((~flagged & (y == 0)).sum())
    return {"flagged_loans": k, "true_positives": tp, "false_positives": fp, "false_negatives": fn,
            "true_negatives": tn, "recall": tp / (tp + fn), "precision": tp / k, "lift": (tp / k) / float(y.mean())}


def risk_deciles(y, score) -> pd.DataFrame:
    """Observed trouble rate by score decile (decile 1 = riskiest tenth)."""
    rank = pd.Series(score).rank(ascending=False, method="first")
    decile = np.ceil(rank / (len(y) / 10)).astype(int).clip(1, 10)
    table = pd.DataFrame({"decile": decile, "trouble": y}).groupby("decile")["trouble"].agg(loans="size", trouble="sum")
    table["observed_rate"] = table["trouble"] / table["loans"]
    return table.reset_index()


def cv_permutation_importance(X, y, make_model, columns, repeats=2):
    """Permutation importance (drop in AUC when one feature is shuffled) on held-out folds, averaged."""
    splitter = RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=SEED + 1)
    runs = []
    for train, test in splitter.split(X, y):
        model = make_model().fit(X.iloc[train][columns], y[train])
        result = permutation_importance(model, X.iloc[test][columns], y[test], scoring="roc_auc",
                                        n_repeats=5, random_state=SEED)
        runs.append(result.importances_mean)
    return pd.Series(np.mean(runs, axis=0), index=columns), pd.Series(np.std(runs, axis=0), index=columns)


def run_experiment(features: pd.DataFrame, out_dir: Path, model_dir: Path, repeats: int = 5) -> dict:
    """The whole experiment on a feature table. Returns results and a `scores` DataFrame ready for the database."""
    out_dir.mkdir(parents=True, exist_ok=True)
    model_dir.mkdir(parents=True, exist_ok=True)

    # ---- sanity checks before any modelling ----
    missing = [c for c in FEATURE_COLUMNS if c not in features.columns]
    if missing:
        raise ValueError(f"Feature table is missing columns: {missing}")
    if not features["loan_id"].is_unique:
        raise ValueError("loan_id must be unique")
    X = features.reset_index(drop=True)
    y = X["is_trouble"].to_numpy()
    if y.sum() < 30:
        raise ValueError(f"Only {int(y.sum())} trouble loans - too few to model responsibly")
    log(f"Loans: {len(y)} | trouble: {int(y.sum())} ({y.mean():.1%}) | features: {len(FEATURE_COLUMNS)}")

    # ---- 1. compare models ----
    log(f"\nCross-validation: 5 folds x {repeats} repeats, stratified")
    results, oof = {}, {}
    results[BASELINE_DUMMY], oof[BASELINE_DUMMY] = cross_validate(
        X, y, lambda: DummyClassifier(strategy="prior"), FEATURE_COLUMNS, 1)
    results[BASELINE_TERMS], oof[BASELINE_TERMS] = cross_validate(X, y, MODELS["logistic regression"], LOAN_COLUMNS, repeats)
    for name, make_model in MODELS.items():
        started = time.time()
        results[name], oof[name] = cross_validate(X, y, make_model, FEATURE_COLUMNS, repeats)
        log(f"  {name:22} AUC {results[name]['roc_auc_mean']:.3f}  PR-AUC {results[name]['pr_auc_mean']:.3f}"
            f"   ({time.time() - started:.0f}s)")
    comparison = pd.DataFrame(results).T.round(3)
    for name in comparison.index:
        comparison.loc[name, "recall_top20"] = round(flag_rule(y, oof[name])["recall"], 3)
    log("\n" + comparison[["roc_auc_mean", "roc_auc_std", "pr_auc_mean", "pr_auc_std", "recall_top20"]].to_string())

    # ---- 2. choose: best mean PR-AUC (PR-AUC suits rare positives); differences below one std are noise ----
    candidates = {name: results[name] for name in MODELS}
    selected = max(candidates, key=lambda name: candidates[name]["pr_auc_mean"])
    best = results[selected]
    ties = [n for n in candidates if n != selected and candidates[n]["pr_auc_mean"] > best["pr_auc_mean"] - best["pr_auc_std"]]
    log(f"\nSelected: {selected}" + (f"  (within one std of: {', '.join(ties)} - treat the choice as a near-tie)" if ties else ""))
    make_selected = MODELS[selected]

    # ---- 3. time-based check: train on earlier loans, test on 1997 loans ----
    dates = pd.to_datetime(X["loan_date"])
    train_mask = (dates < HOLDOUT_START).to_numpy()
    test_mask = ((dates >= HOLDOUT_START) & (dates < HOLDOUT_END)).to_numpy()
    temporal = {"train_loans": int(train_mask.sum()), "train_trouble": int(y[train_mask].sum()),
                "test_loans": int(test_mask.sum()), "test_trouble": int(y[test_mask].sum())}
    if temporal["test_trouble"] >= 5 and temporal["train_trouble"] >= 5:
        for label, make_model, cols in ((selected, make_selected, FEATURE_COLUMNS),
                                        (BASELINE_TERMS, MODELS["logistic regression"], LOAN_COLUMNS)):
            fitted = make_model().fit(X.loc[train_mask, cols], y[train_mask])
            score = fitted.predict_proba(X.loc[test_mask, cols])[:, 1]
            temporal[label] = {"roc_auc": float(roc_auc_score(y[test_mask], score)),
                               "pr_auc": float(average_precision_score(y[test_mask], score))}
        log(f"Time-based check (train before 1997, test 1997): {selected} AUC {temporal[selected]['roc_auc']:.3f}, "
            f"loan terms only AUC {temporal[BASELINE_TERMS]['roc_auc']:.3f}")

    # ---- 4. the business rule: review the riskiest 20% ----
    score = oof[selected]
    rule = flag_rule(y, score)
    deciles = risk_deciles(y, score)
    log(f"\nRule 'review the riskiest {FLAG_FRACTION:.0%}' ({rule['flagged_loans']} loans): catches {rule['true_positives']} of "
        f"{int(y.sum())} trouble loans (recall {rule['recall']:.0%}), precision {rule['precision']:.0%}, lift {rule['lift']:.1f}x")

    # ---- 5. importance, final model, explanations ----
    log("\nPermutation importance (held-out folds) ...")
    imp_mean, imp_std = cv_permutation_importance(X, y, make_selected, FEATURE_COLUMNS, repeats=max(1, min(2, repeats)))
    importance = pd.DataFrame({"importance_auc_drop": imp_mean, "std": imp_std}).sort_values("importance_auc_drop", ascending=False)
    log(importance.head(8).round(4).to_string())

    final_model = make_selected().fit(X[FEATURE_COLUMNS], y)
    reference = X[FEATURE_COLUMNS].median()
    factors = top_factors(final_model, X[FEATURE_COLUMNS], reference, top_n=3)
    n = len(X)
    rank = pd.Series(score).rank(ascending=False, method="first").astype(int)
    band = np.where(rank <= FLAG_FRACTION * n, "high", np.where(rank <= MEDIUM_FRACTION * n, "medium", "low"))
    scores = pd.DataFrame({"loan_id": X["loan_id"], "risk_score": score, "risk_rank": rank.to_numpy(),
                           "risk_band": band, "top_factors": factors})

    # ---- save everything ----
    joblib.dump({"model": final_model, "features": FEATURE_COLUMNS, "reference_median": reference,
                 "model_name": selected, "trained_on_loans": n}, model_dir / "loan_risk_model.joblib")
    comparison.to_csv(out_dir / "model_comparison.csv")
    importance.to_csv(out_dir / "feature_importance.csv")
    deciles.to_csv(out_dir / "risk_deciles.csv", index=False)
    summary = {"loans": n, "trouble_loans": int(y.sum()), "base_rate": float(y.mean()), "selected_model": selected,
               "cv_repeats": repeats, "cv_results": results, "time_based_check": temporal,
               "flag_rule_top20": rule, "risk_deciles": deciles.to_dict(orient="records")}
    (out_dir / "metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _plots(out_dir, y, score, selected, results, importance, deciles)
    log(f"\nSaved model to {model_dir} and reports to {out_dir}")
    return {"summary": summary, "scores": scores, "importance": importance, "deciles": deciles,
            "comparison": comparison, "selected": selected}


def _plots(out_dir, y, score, selected, results, importance, deciles):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    fpr, tpr, _ = roc_curve(y, score)
    axes[0].plot(fpr, tpr, label=f"{selected} (CV AUC {results[selected]['roc_auc_mean']:.2f})")
    axes[0].plot([0, 1], [0, 1], "--", color="grey", label="no skill")
    axes[0].set(title="ROC curve (out-of-fold scores)", xlabel="False positive rate", ylabel="True positive rate")
    axes[0].legend(loc="lower right")
    precision, recall, _ = precision_recall_curve(y, score)
    axes[1].plot(recall, precision, label=f"{selected} (CV PR-AUC {results[selected]['pr_auc_mean']:.2f})")
    axes[1].axhline(y.mean(), ls="--", color="grey", label=f"base rate {y.mean():.0%}")
    axes[1].set(title="Precision-recall curve", xlabel="Recall", ylabel="Precision", ylim=(0, 1.02))
    axes[1].legend(loc="center right")
    fig.tight_layout()
    fig.savefig(out_dir / "roc_pr.png", dpi=130)
    plt.close(fig)

    top = importance.head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.barh(top.index, top["importance_auc_drop"], xerr=top["std"], color="#2f6f9f")
    ax.set(title="Permutation importance (drop in AUC when shuffled)", xlabel="AUC drop")
    fig.tight_layout()
    fig.savefig(out_dir / "feature_importance.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 4))
    ax.bar(deciles["decile"], deciles["observed_rate"] * 100, color="#c0504d")
    ax.axhline(y.mean() * 100, ls="--", color="grey", label=f"overall {y.mean():.0%}")
    ax.set(title="Observed trouble rate by risk decile (1 = riskiest)", xlabel="Risk decile", ylabel="% of loans in trouble",
           xticks=range(1, 11))
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "risk_deciles.png", dpi=130)
    plt.close(fig)


def main(argv=None) -> None:
    from db_config import PROJECT_DIR, get_password
    from ml import data_access
    from ml.features import build_loan_features

    parser = argparse.ArgumentParser(description="Train and evaluate the loan-trouble model (P1).")
    parser.add_argument("--repeats", type=int, default=5, help="cross-validation repeats (default 5)")
    parser.add_argument("--quick", action="store_true", help="1 repeat, for a fast smoke test")
    parser.add_argument("--write-db", action="store_true", help="replace ml.loan_risk_scores with the new scores")
    args = parser.parse_args(argv)

    password = get_password()
    log("Reading model inputs from PostgreSQL (read-only) ...")
    frames = data_access.load_frames(password)
    features = build_loan_features(*frames)
    result = run_experiment(features, PROJECT_DIR / "reports" / "ml", PROJECT_DIR / "models",
                            repeats=1 if args.quick else args.repeats)
    if args.write_db:
        count = data_access.write_scores(result["scores"], result["selected"], password)
        log(f"Wrote {count} rows to ml.loan_risk_scores")
    else:
        log("Scores were NOT written to the database. Add --write-db to store them.")
