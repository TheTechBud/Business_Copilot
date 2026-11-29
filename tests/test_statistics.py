"""Tests for the statistical helpers (no database needed). Known answers are worked out by hand."""

import numpy as np
import pytest

from analysis.loan_statistics import bootstrap_median_diff, cliffs_delta, holm_adjust, permutation_chi2_p, wilson_ci


def test_wilson_interval_for_the_loan_trouble_rate():
    low, high = wilson_ci(76, 682)
    assert low == pytest.approx(0.0899, abs=0.001) and high == pytest.approx(0.1371, abs=0.001)


def test_wilson_interval_stays_inside_0_and_1_even_with_no_successes():
    low, high = wilson_ci(0, 20)
    assert low == pytest.approx(0.0, abs=1e-9) and 0.0 < high < 0.2


def test_holm_adjustment_matches_a_hand_calculation():
    # sorted p = .01, .03, .04  ->  .01*3 = .03, .03*2 = .06, .04*1 = .04 -> running max .03, .06, .06
    assert holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_holm_never_exceeds_one_and_never_lowers_a_p_value():
    raw = [0.2, 0.6, 0.9]
    adjusted = holm_adjust(raw)
    assert all(a >= r for a, r in zip(adjusted, raw)) and max(adjusted) <= 1.0


def test_cliffs_delta_extremes():
    assert cliffs_delta(u_statistic=10 * 20, n1=10, n2=20) == pytest.approx(1.0)    # sample 1 always larger
    assert cliffs_delta(u_statistic=0, n1=10, n2=20) == pytest.approx(-1.0)         # always smaller
    assert cliffs_delta(u_statistic=100, n1=10, n2=20) == pytest.approx(0.0)        # no tendency


def test_bootstrap_interval_contains_the_true_difference():
    rng = np.random.default_rng(1)
    a, b = rng.normal(110, 10, 300), rng.normal(100, 10, 300)
    difference, low, high = bootstrap_median_diff(a, b, n_boot=1000)
    assert low < 10 < high and low < difference < high


def test_permutation_test_separates_dependent_from_independent_data():
    rng = np.random.default_rng(2)
    groups = rng.integers(0, 4, 400)
    independent = rng.integers(0, 2, 400)
    dependent = (groups == 3).astype(int)                      # group 3 always "1", the others always "0"
    assert permutation_chi2_p(groups, independent, 4, n_perm=500) > 0.05
    assert permutation_chi2_p(groups, dependent, 4, n_perm=500) < 0.01
