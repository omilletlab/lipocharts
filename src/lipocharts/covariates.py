"""Validation and normalisation of the covariates sex and age."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from numbers import Real
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

#: Accepted sex values (compared case-insensitively) and their canonical form.
SEX_ALIASES: dict[str, str] = {
    "female": "female",
    "f": "female",
    "male": "male",
    "m": "male",
}

_MAX_REPORTED = 10


@dataclass(frozen=True, slots=True)
class AgeResolution:
    """Ages as given and as used to select a reference table.

    Attributes
    ----------
    age_input
        Ages as given.
    age_used
        Integer ages used for the lookup: truncated towards zero, then
        limited to the model's age range (legacy semantics).
    truncated
        True where a non-integer age inside the range was truncated.
    clamped
        True where the age was outside the range and was limited to it.
    """

    age_input: NDArray[np.float64]
    age_used: NDArray[np.int64]
    truncated: NDArray[np.bool_]
    clamped: NDArray[np.bool_]


def normalize_sex(
    values: ArrayLike, ids: Sequence[Any] | None = None
) -> NDArray[np.str_]:
    """Map sex values to ``"female"`` or ``"male"``.

    Accepted values are ``male``, ``female``, ``M`` and ``F``, in any letter
    case. Anything else, including missing values, raises an error.

    Parameters
    ----------
    values
        Sex values, one per sample.
    ids
        Sample identifiers used in error messages. Defaults to row positions.

    Returns
    -------
    numpy.ndarray
        Canonical values ``"female"`` or ``"male"``.

    Raises
    ------
    ValueError
        If any value is missing or not recognised. The message lists the
        samples and the offending values.
    """
    items = _as_object_vector(values)
    labels = _labels(ids, items.size)
    canonical: list[str] = []
    problems: list[str] = []
    for label, value in zip(labels, items, strict=True):
        code = SEX_ALIASES.get(value.casefold()) if isinstance(value, str) else None
        if code is None:
            problems.append(f"{label}: {value!r}")
            canonical.append("")
        else:
            canonical.append(code)
    if problems:
        raise ValueError(
            "Unrecognised or missing sex for "
            f"{_summarise(problems)}. Accepted values: male, female, M, F "
            "(any letter case)."
        )
    return np.array(canonical, dtype=str)


def resolve_age(
    ages: ArrayLike,
    age_min: int,
    age_max: int,
    ids: Sequence[Any] | None = None,
) -> AgeResolution:
    """Resolve ages to the integer ages of the reference tables.

    Legacy semantics (``labutils::compute_model_qps``): ages below
    ``age_min`` or above ``age_max`` are limited to the range; other ages are
    truncated towards zero (26.8 becomes 26). There is no interpolation
    between ages.

    Parameters
    ----------
    ages
        Ages in years, one per sample. Must be real numbers.
    age_min, age_max
        Age range covered by the reference tables.
    ids
        Sample identifiers used in error messages. Defaults to row positions.

    Returns
    -------
    AgeResolution
        Input ages, ages used, and flags for truncated and clamped ages.

    Raises
    ------
    ValueError
        If any age is missing or not a real number. The message lists the
        samples and the offending values.
    """
    items = _as_object_vector(ages)
    labels = _labels(ids, items.size)
    numeric: list[float] = []
    problems: list[str] = []
    for label, value in zip(labels, items, strict=True):
        if isinstance(value, Real) and not isinstance(value, bool | np.bool_):
            number = float(value)
            if not math.isnan(number):
                numeric.append(number)
                continue
        problems.append(f"{label}: {value!r}")
        numeric.append(math.nan)
    if problems:
        raise ValueError(
            f"Missing or non-numeric age for {_summarise(problems)}. "
            "Ages must be numbers (years)."
        )

    age_input = np.array(numeric, dtype=float)
    below = age_input < age_min
    above = age_input > age_max
    clamped = below | above
    truncated = ~clamped & (age_input != np.trunc(age_input))
    age_used = np.where(
        below, age_min, np.where(above, age_max, np.trunc(age_input))
    ).astype(np.int64)
    return AgeResolution(
        age_input=age_input,
        age_used=age_used,
        truncated=truncated,
        clamped=clamped,
    )


def _as_object_vector(values: ArrayLike) -> NDArray[np.object_]:
    if isinstance(values, str):
        values = [values]
    array = np.asarray(values, dtype=object)
    return array.reshape(-1) if array.ndim else array.reshape(1)


def _labels(ids: Sequence[Any] | None, n: int) -> list[str]:
    if ids is None:
        return [f"row {i}" for i in range(n)]
    labels = [str(i) for i in ids]
    if len(labels) != n:
        raise ValueError(f"Expected {n} sample identifiers, got {len(labels)}.")
    return labels


def _summarise(problems: list[str]) -> str:
    shown = ", ".join(problems[:_MAX_REPORTED])
    extra = len(problems) - _MAX_REPORTED
    suffix = f" and {extra} more" if extra > 0 else ""
    return f"{len(problems)} sample(s): {shown}{suffix}"
