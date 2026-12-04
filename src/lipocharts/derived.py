"""Derived variables computed from Bruker values.

Phase 1 implements only ``LDL5_LDL2 = L5PN / L2PN``, exactly as the legacy
report (a plain ratio of particle numbers, unitless, no logarithm).
"""

from __future__ import annotations

import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from lipocharts.exceptions import LipochartsWarning

_MAX_REPORTED = 10


@dataclass(frozen=True, slots=True)
class DerivedVariable:
    """A variable computed from other variables.

    Attributes
    ----------
    code
        Canonical code of the derived variable.
    components
        Canonical codes of the variables it is computed from.
    formula
        Formula as text (documentation).
    compute
        Function receiving the component columns (in order) and returning
        the derived values.
    """

    code: str
    components: tuple[str, ...]
    formula: str
    compute: Callable[..., pd.Series]


DERIVED_VARIABLES: Mapping[str, DerivedVariable] = {
    "LDL5_LDL2": DerivedVariable(
        code="LDL5_LDL2",
        components=("L5PN", "L2PN"),
        formula="L5PN / L2PN",
        compute=lambda l5pn, l2pn: l5pn / l2pn,
    ),
}


def compute_derived(
    values: pd.DataFrame,
    codes: Sequence[str],
    ids: Sequence[object],
) -> pd.DataFrame:
    """Compute derived variables from component columns.

    Parameters
    ----------
    values
        Numeric columns named by canonical code.
    codes
        Derived variables to compute (keys of `DERIVED_VARIABLES`).
    ids
        Sample identifiers, used in warnings.

    Returns
    -------
    pandas.DataFrame
        One column per derived variable, aligned with ``values``.

    Warns
    -----
    LipochartsWarning
        When a component column is absent (the derived variable is all NA),
        when a component value is missing for some samples (NA for those
        samples), or when a division by zero gives an infinite value.
    """
    result = pd.DataFrame(index=values.index)
    for code in codes:
        spec = DERIVED_VARIABLES[code]
        absent = [c for c in spec.components if c not in values.columns]
        if absent:
            warnings.warn(
                f"{code} ({spec.formula}) is NA for all samples: missing "
                f"component column(s) {', '.join(absent)}.",
                LipochartsWarning,
                stacklevel=3,
            )
            result[code] = np.nan
            continue

        components = [values[c] for c in spec.components]
        missing = pd.concat(components, axis=1).isna().any(axis=1).to_numpy()
        if missing.any():
            warnings.warn(
                f"{code} ({spec.formula}) is NA for "
                f"{_describe(ids, missing)}: missing component value.",
                LipochartsWarning,
                stacklevel=3,
            )
        with np.errstate(divide="ignore", invalid="ignore"):
            derived = spec.compute(*components).astype(float)
        infinite = np.isinf(derived.to_numpy())
        if infinite.any():
            warnings.warn(
                f"{code} ({spec.formula}) is infinite for "
                f"{_describe(ids, infinite)}: division by zero.",
                LipochartsWarning,
                stacklevel=3,
            )
        result[code] = derived
    return result


def _describe(ids: Sequence[object], mask: np.ndarray) -> str:
    selected = [str(i) for i, m in zip(ids, mask, strict=True) if m]
    shown = ", ".join(selected[:_MAX_REPORTED])
    extra = len(selected) - _MAX_REPORTED
    suffix = f" and {extra} more" if extra > 0 else ""
    return f"{len(selected)} sample(s) ({shown}{suffix})"
