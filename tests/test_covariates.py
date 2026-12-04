"""Tests for lipocharts.covariates."""

import numpy as np
import pytest

from lipocharts.covariates import normalize_sex, resolve_age


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("male", "male"),
        ("Male", "male"),
        ("M", "male"),
        ("m", "male"),
        ("female", "female"),
        ("FEMALE", "female"),
        ("F", "female"),
        ("f", "female"),
    ],
)
def test_accepted_sex_values(value: str, expected: str) -> None:
    assert normalize_sex([value])[0] == expected


def test_sex_scalar_string() -> None:
    np.testing.assert_array_equal(normalize_sex("F"), ["female"])


@pytest.mark.parametrize("value", ["X", "hombre", " male", "", None, np.nan, 1])
def test_unrecognised_sex_raises(value) -> None:
    with pytest.raises(ValueError, match="Unrecognised or missing sex"):
        normalize_sex(["male", value])


def test_sex_error_names_samples_and_values() -> None:
    with pytest.raises(ValueError) as excinfo:
        normalize_sex(["male", "X", None], ids=["S1", "S2", "S3"])
    message = str(excinfo.value)
    assert "2 sample(s)" in message
    assert "S2: 'X'" in message
    assert "S3: None" in message
    assert "S1" not in message


def test_age_legacy_semantics() -> None:
    ages = [15, 19.5, 20, 20.5, 26.8, 89.99, 90, 90.5, 100]
    result = resolve_age(ages, 20, 90)
    np.testing.assert_array_equal(result.age_used, [20, 20, 20, 20, 26, 89, 90, 90, 90])
    np.testing.assert_array_equal(
        result.clamped, [True, True, False, False, False, False, False, True, True]
    )
    np.testing.assert_array_equal(
        result.truncated,
        [False, False, False, True, True, True, False, False, False],
    )
    np.testing.assert_array_equal(result.age_input, ages)
    assert result.age_used.dtype == np.int64


def test_numpy_and_integer_ages_are_accepted() -> None:
    result = resolve_age(np.array([30, 40], dtype=np.int32), 20, 90)
    np.testing.assert_array_equal(result.age_used, [30, 40])


@pytest.mark.parametrize("value", [None, np.nan, "26", True])
def test_missing_or_non_numeric_age_raises(value) -> None:
    with pytest.raises(ValueError, match="Missing or non-numeric age"):
        resolve_age([30, value], 20, 90)


def test_age_error_names_samples_and_values() -> None:
    with pytest.raises(ValueError) as excinfo:
        resolve_age([30, None], 20, 90, ids=["A", "B"])
    assert "B: None" in str(excinfo.value)


def test_ids_length_must_match() -> None:
    with pytest.raises(ValueError, match="Expected 2 sample identifiers"):
        normalize_sex(["male", "female"], ids=["only-one"])
