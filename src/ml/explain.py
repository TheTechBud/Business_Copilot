"""
explain.py - "why did this loan get a high risk score?" for any scikit-learn model.

Method (a simple what-if, NOT a causal claim): for each feature, replace this loan's value with the typical
(median) value and see how much the risk score drops. A big drop means that feature is pushing this loan's score up.
It is one-feature-at-a-time, so interactions between features are not separated (SHAP would do that).
"""

from __future__ import annotations

import pandas as pd

from ml.features import FEATURE_LABELS


def contributions(model, X: pd.DataFrame, reference: pd.Series) -> pd.DataFrame:
    """score(actual) - score(feature set to typical), one column per feature. Positive = raises this loan's risk."""
    base = model.predict_proba(X)[:, 1]
    out = {}
    for column in X.columns:
        altered = X.copy()
        altered[column] = reference[column]
        out[column] = base - model.predict_proba(altered)[:, 1]
    return pd.DataFrame(out, index=X.index)


def top_factors(model, X: pd.DataFrame, reference: pd.Series, top_n: int = 3) -> list[list[dict]]:
    """For every row of X: the top_n features that raise its risk the most (only those with a positive effect)."""
    contrib = contributions(model, X, reference)
    result = []
    for index in X.index:
        row = contrib.loc[index].sort_values(ascending=False).head(top_n)
        result.append([
            {"feature": feature, "label": FEATURE_LABELS.get(feature, feature),
             "value": None if pd.isna(X.loc[index, feature]) else round(float(X.loc[index, feature]), 2),
             "typical": round(float(reference[feature]), 2), "effect": round(float(effect), 4)}
            for feature, effect in row.items() if effect > 0
        ])
    return result
