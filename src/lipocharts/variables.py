"""Dictionary of the variables in the reference tables (``variables.csv``)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import MappingProxyType
from typing import Literal

Origin = Literal["bruker", "derived_nmr", "lab", "derived_lab", ""]


@dataclass(frozen=True, slots=True)
class Variable:
    """Description of one variable.

    Attributes
    ----------
    code
        Canonical code, as used in the reference tables (e.g. ``"LDCH"``).
    label
        Human-readable name (e.g. ``"LDL Cholesterol"``).
    group
        Group in the legacy dictionary (e.g. ``"Cholesterol"``).
    unit
        Unit, or an empty string for unitless ratios.
    origin
        ``bruker``, ``derived_nmr``, ``lab``, ``derived_lab``, or empty while
        pending.
    formula
        Formula for derived variables, empty otherwise.
    formula_status
        ``confirmed`` for derived variables, ``pending`` if undefined.
    source
        Where the definition comes from.
    phase
        ``"1"`` for variables with a packaged table now, ``"2"`` for planned
        variables, empty while pending.
    """

    code: str
    label: str
    group: str
    unit: str
    origin: Origin
    formula: str
    formula_status: str
    source: str
    phase: str


@cache
def load_variables() -> MappingProxyType[str, Variable]:
    """Return all variables in ``variables.csv``, keyed by code.

    The result is cached and read-only.

    Returns
    -------
    mappingproxy of str to Variable
        The 128 variables of the legacy tables, in dictionary order (see
        `Variable` for their fields).

    Examples
    --------
    >>> variables = load_variables()
    >>> len(variables), variables["LDL5_LDL2"].origin
    (128, 'derived_nmr')
    """
    text = (files("lipocharts") / "data" / "variables.csv").read_text(encoding="utf-8")
    variables = {
        row["code"]: Variable(**row)  # type: ignore[arg-type]
        for row in csv.DictReader(io.StringIO(text))
    }
    return MappingProxyType(variables)


def bruker_variables() -> tuple[Variable, ...]:
    """Return the 112 variables reported by Bruker B.I.LISA, sorted by code."""
    return tuple(v for v in load_variables().values() if v.origin == "bruker")
