"""Tests for lipocharts.qps.

The first block ports the testthat cases of labutils::compute_qps one to one
(reference/r_lib/tests/testthat/test-qps_functions.R).
"""

import numpy as np
import pytest

from lipocharts.qps import quantile_position

P_REF = [0, 0.25, 0.5, 0.75, 1]
Q_REF = [10, 30, 50, 70, 90]


# ---- Ported from labutils (testthat) ---------------------------------------


def test_basic_boundary_and_intermediate_cases() -> None:
    assert quantile_position(5, P_REF, Q_REF) == 0
    assert quantile_position(100, P_REF, Q_REF) == 1
    assert quantile_position(10, P_REF, Q_REF) == 0
    assert quantile_position(50, P_REF, Q_REF) == 0.5
    assert quantile_position(90, P_REF, Q_REF) == 1
    assert quantile_position(40, P_REF, Q_REF) == 0.375


def test_missing_values() -> None:
    assert np.isnan(quantile_position(np.nan, P_REF, Q_REF))


def test_vectors() -> None:
    result = quantile_position([10, 40, 90], P_REF, Q_REF)
    np.testing.assert_array_equal(result, [0, 0.375, 1])


def test_identical_adjacent_quantiles_midpoint() -> None:
    assert quantile_position(30, P_REF, [10, 30, 30, 70, 90]) == 0.375


def test_truncation_to_0_and_1() -> None:
    probs = [0.025, 0.25, 0.5, 0.75, 0.975]
    assert quantile_position(5, probs, Q_REF) == 0
    assert quantile_position(100, probs, Q_REF) == 1
    assert quantile_position(10, probs, Q_REF) == 0.025


# ---- Additional behaviour --------------------------------------------------


def test_tail_jump_is_preserved() -> None:
    probs = [0.025, 0.25, 0.5, 0.75, 0.975]
    below, at, above = np.nextafter(10, 0), 10, np.nextafter(10, 20)
    result = quantile_position([below, at, above], probs, Q_REF)
    assert result[0] == 0
    assert result[1] == 0.025
    assert 0.025 < result[2] < 0.026


def test_interpolation_after_tied_quantiles() -> None:
    # findInterval semantics: the bracket is the last quantile <= x.
    assert quantile_position(50, P_REF, [10, 30, 30, 70, 90]) == pytest.approx(0.625)


def test_infinite_values_are_truncated() -> None:
    result = quantile_position([-np.inf, np.inf], P_REF, Q_REF)
    np.testing.assert_array_equal(result, [0, 1])


def test_row_wise_tables_broadcast() -> None:
    probs = np.tile(P_REF, (3, 1))
    quants = np.array([Q_REF, [0, 1, 2, 3, 4], [100, 200, 300, 400, 500]])
    result = quantile_position([40, 2, 600], probs, quants)
    np.testing.assert_array_equal(result, [0.375, 0.5, 1])


def test_scalar_input_returns_zero_dimensional_array() -> None:
    result = quantile_position(40, P_REF, Q_REF)
    assert result.shape == ()


@pytest.mark.parametrize(
    ("probs", "quants", "message"),
    [
        ([0, 0.5, 1], Q_REF, "5 values"),
        (P_REF, [10, 30, 50], "5 values"),
        (P_REF, [10, 30, np.nan, 70, 90], "finite"),
        (P_REF, [10, 50, 30, 70, 90], "non-decreasing"),
    ],
)
def test_invalid_reference_quantiles(probs, quants, message) -> None:
    with pytest.raises(ValueError, match=message):
        quantile_position(40, probs, quants)
