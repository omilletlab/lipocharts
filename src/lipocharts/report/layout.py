"""Which variable goes where in the report figures."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from lipocharts.variables import bruker_variables

#: Heatmap columns, left to right (legacy order).
HEATMAP_GROUPS = (
    "Particle Number",
    "Apo-A1",
    "Apo-A2",
    "Apo-B",
    "Cholesterol",
    "Free Cholesterol",
    "Phospholipids",
    "Triglycerides",
)

#: Lipoprotein families, in the legacy row order after "Total".
FAMILIES = ("HDL", "LDL", "IDL", "VLDL")

#: Calculated parameters panel, top to bottom: (code, label).
CALCULATED = (
    ("ABA1", "Apo-B/Apo-A1"),
    ("LDHD", "LDL-Chol/HDL-Chol"),
    ("LDL5_LDL2", r"$\log_2$(HD/LD-LDL)"),
)


@dataclass(frozen=True, slots=True)
class HeatmapLayout:
    """Rows, columns and the variable code of each heatmap cell.

    Attributes
    ----------
    rows
        Subtypes, top to bottom (``Total``, ``HDL``, ``HDL-1``, ...).
    columns
        Groups, left to right (`HEATMAP_GROUPS`).
    cells
        ``(row, column) -> variable code``; cells without a variable are
        absent.
    """

    rows: tuple[str, ...]
    columns: tuple[str, ...]
    cells: dict[tuple[str, str], str]


@cache
def heatmap_layout() -> HeatmapLayout:
    """Build the heatmap layout from the variable dictionary.

    As in the legacy report: particle numbers (``*PN``) form their own group,
    the calculated parameters (``ABA1``, ``LDHD``) are left out, and the
    subtype is the label without its group name (``"LDL-1 Particle Number"``
    gives ``"LDL-1"``; an empty remainder gives ``"Total"``).
    """
    cells: dict[tuple[str, str], str] = {}
    for variable in bruker_variables():
        group = "Particle Number" if variable.code.endswith("PN") else variable.group
        if group not in HEATMAP_GROUPS:
            continue
        subtype = variable.label.replace(group, "", 1).strip() or "Total"
        key = (subtype, group)
        if key in cells:
            raise ValueError(f"Two variables for heatmap cell {key}.")
        cells[key] = variable.code
    rows = tuple(sorted({row for row, _ in cells}, key=_row_order))
    return HeatmapLayout(rows=rows, columns=HEATMAP_GROUPS, cells=cells)


def _row_order(subtype: str) -> tuple[int, int, int]:
    if subtype == "Total":
        return (-1, 0, 0)
    match = re.fullmatch(r"([A-Za-z]+)-?(\d*)", subtype)
    if match is None or match.group(1) not in FAMILIES:
        raise ValueError(f"Unexpected heatmap subtype {subtype!r}.")
    number = int(match.group(2)) if match.group(2) else 0
    return (FAMILIES.index(match.group(1)), number, 0)
