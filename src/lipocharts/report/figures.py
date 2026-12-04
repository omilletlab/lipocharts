"""Panels of the report page, drawn on matplotlib axes."""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Wedge

from lipocharts.report.layout import CALCULATED, heatmap_layout

#: Sequential blues (legacy colours), light = low QPS, dark = high QPS.
QPS_CMAP = LinearSegmentedColormap.from_list(
    "lipocharts_qps", ["#d0e1f2", "#6baed6", "#08306b"]
).with_extremes(bad="white")
QPS_TICKS = (0, 0.1, 0.25, 0.5, 0.75, 0.9, 1)

#: MetSCORE bands (legacy limits): (upper limit, label, colour). Okabe-Ito
#: green, yellow, orange, vermillion: distinguishable with colour-vision
#: deficiency (checked with a CVD simulator); band names are always written,
#: and segments have a thin grey edge because yellow is faint on white.
METSCORE_BANDS = (
    (0.25, "Optimal", "#009E73"),
    (0.50, "Moderate", "#F0E442"),
    (0.75, "High", "#E69F00"),
    (math.inf, "Very High", "#D55E00"),
)
BAND_EDGE = "#8c8c8c"

#: Short captions under the two bottom panels (PDF and app). The numbers point
#: to `REFERENCES`.
CALCULATED_CAPTION = r"$\log_2$(HD/LD-LDL) > 0: more LDL-5 than LDL-2 particles.¹"
METSCORE_CAPTION = (
    "0 = asymptomatic, 1 = metabolic syndrome profile. Not a clinical diagnosis.²"
)

#: Notes shown across the full width, below both panels. The threshold of
#: log2(HD/LD-LDL) is descriptive: Minaee et al. (2026) support the direction
#: of the association with BMI, not the threshold. MetSCORE: metscore package
#: documentation; its bands are the display categories of the legacy report.
NOTES_TITLE = "Notes (informative only; cut-offs are not results of this report)"
NOTES = (
    "Literature cut-offs: ApoB/ApoA1 >0.9 in men, >0.8 in women;³ "
    "LDL/HDL >3.0 in men, >2.5 in women.⁴",
    r"$\log_2$(HD/LD-LDL) > 0 is a descriptive threshold, not a clinical cut-off. "
    "A higher LDL-5/LDL-2 ratio has been associated with higher BMI.¹",
    "MetSCORE uses serum NMR metabolites and lipoproteins.² Bands: Optimal < 0.25, "
    "Moderate < 0.5, High < 0.75, Very High.",
)

#: Numbered references of the captions and notes.
REFERENCES = (
    "¹ Minaee N, et al. Int J Obes. 2026;50:2195-2204. "
    "https://doi.org/10.1038/s41366-026-02172-6",
    "² Gil-Redondo R, et al. Cardiovasc Diabetol. 2024;23:272. "
    "https://doi.org/10.1186/s12933-024-02363-3",
    "³ Walldius G, Jungner I. J Intern Med. 2004;255:188-205. "
    "https://doi.org/10.1046/j.1365-2796.2003.01276.x",
    "⁴ Millán J, et al. Vasc Health Risk Manag. 2009;5:757-765. "
    "https://doi.org/10.2147/vhrm.s6269",
)


def _column_label(group: str) -> str:
    unit = "nmol/L" if group == "Particle Number" else "mg/dL"
    return group.replace(" ", "\n") + f"\n({unit})"


def _text_colour(qps: float) -> str:
    """Black or white, whichever contrasts more with the cell colour.

    The legacy report switched to white at QPS >= 0.75; using the luminance
    of the actual colour also keeps mid-dark cells readable.
    """
    if math.isnan(qps):
        return "black"
    red, green, blue, _ = QPS_CMAP(qps)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "black" if luminance > 0.5 else "white"


def draw_heatmap(
    ax: Axes,
    colorbar_ax: Axes,
    values: Mapping[str, float],
    qps: Mapping[str, float],
) -> None:
    """Lipoprotein heatmap: fill = QPS, label = measured value."""
    layout = heatmap_layout()
    n_rows, n_cols = len(layout.rows), len(layout.columns)
    grid = np.full((n_rows, n_cols), np.nan)
    for (row, column), code in layout.cells.items():
        i, j = layout.rows.index(row), layout.columns.index(column)
        grid[i, j] = qps.get(code, math.nan)
        value = values.get(code, math.nan)
        if not math.isnan(value):
            ax.text(
                j + 0.5,
                i + 0.5,
                f"{value:.2f}",
                ha="center",
                va="center",
                fontsize=7.5,
                color=_text_colour(grid[i, j]),
            )
    mesh = ax.pcolormesh(
        np.ma.masked_invalid(grid),
        cmap=QPS_CMAP,
        vmin=0,
        vmax=1,
        edgecolors="white",
        linewidth=0.8,
    )
    ax.set_xlim(0, n_cols)
    ax.set_ylim(n_rows, 0)
    ax.set_xticks(np.arange(n_cols) + 0.5, [_column_label(g) for g in layout.columns])
    ax.set_yticks(np.arange(n_rows) + 0.5, layout.rows)
    ax.xaxis.tick_top()
    ax.tick_params(axis="y", length=0, labelsize=7.5)
    ax.tick_params(axis="x", length=0, labelsize=7)
    for label in ax.get_xticklabels():  # column headings
        label.set_fontweight("bold")
    for spine in ax.spines.values():
        spine.set_visible(False)

    colorbar = ax.figure.colorbar(mesh, cax=colorbar_ax, orientation="horizontal")
    colorbar.set_ticks(QPS_TICKS, labels=[f"{t:.2f}" for t in QPS_TICKS])
    colorbar.ax.tick_params(labelsize=7)
    colorbar.set_label("Quantile position score (QPS)", fontsize=8)


def draw_calculated(
    ax: Axes, values: Mapping[str, float], qps: Mapping[str, float]
) -> None:
    """Calculated parameters: fill = QPS, label = value (log2 for HD/LD-LDL)."""
    n = len(CALCULATED)
    grid = np.array([[qps.get(code, math.nan)] for code, _ in CALCULATED])
    ax.pcolormesh(
        np.ma.masked_invalid(grid),
        cmap=QPS_CMAP,
        vmin=0,
        vmax=1,
        edgecolors="white",
        linewidth=3,
    )
    for i, (code, _) in enumerate(CALCULATED):
        value = values.get(code, math.nan)
        if code == "LDL5_LDL2":
            value = math.log2(value) if value > 0 and math.isfinite(value) else math.nan
        if not math.isnan(value):
            ax.text(
                0.5,
                i + 0.5,
                f"{value:.2f}",
                ha="center",
                va="center",
                fontsize=8.5,
                color=_text_colour(grid[i, 0]),
            )
    ax.set_xlim(0, 1)
    ax.set_ylim(n, 0)
    ax.set_xticks([])
    ax.set_yticks(np.arange(n) + 0.5, [label for _, label in CALCULATED])
    ax.tick_params(length=0, labelsize=8)
    for spine in ax.spines.values():
        spine.set_visible(False)


def metscore_band(value: float) -> tuple[str, str]:
    """``(label, colour)`` of the MetSCORE band that contains ``value``."""
    for upper, label, colour in METSCORE_BANDS:
        if value < upper:
            return label, colour
    _, label, colour = METSCORE_BANDS[-1]
    return label, colour


def _angle(value: float) -> float:
    """Gauge angle in degrees: 0 -> 180 (left), 1 -> 0 (right)."""
    return 180 - 180 * value


#: Gauge extent in data units (x, y) and its inner ring (outer radius, width).
_GAUGE_X = (-1.55, 1.55)
_GAUGE_Y = (-0.25, 1.22)
_RING_RADIUS, _RING_WIDTH = 0.9, 0.24


def _points_per_unit(ax: Axes) -> float:
    """Font points per data unit of the gauge, given the size of its axes.

    The gauge keeps its aspect ratio, so the scale is set by the dimension
    that limits it. Sizing the central texts with it keeps the same
    proportions (and the same space around them) at any panel size.
    """
    position = ax.get_position()
    width = position.width * ax.figure.get_figwidth() * 72
    height = position.height * ax.figure.get_figheight() * 72
    return min(
        width / (_GAUGE_X[1] - _GAUGE_X[0]), height / (_GAUGE_Y[1] - _GAUGE_Y[0])
    )


def draw_metscore(ax: Axes, value: float | None) -> None:
    """Half-donut gauge from 0 (left, asymptomatic) to 1 (right, MetS).

    The inner ring is filled up to the value with the colour of its band; a
    thin outer ring shows the four bands with their names. The value and the
    band name are written in the centre, sized to the gauge so they keep clear
    of the ring and of each other (the panel title is set by the page).
    """
    ax.set_xlim(*_GAUGE_X)
    ax.set_ylim(*_GAUGE_Y)
    ax.set_aspect("equal")
    ax.set_axis_off()
    scale = _points_per_unit(ax)
    ax.add_patch(
        Wedge((0, 0), _RING_RADIUS, 0, 180, width=_RING_WIDTH, facecolor="#eeeeee")
    )
    if value is None:
        ax.text(0, 0.25, "MetSCORE\nnot computed", ha="center", va="center",
                fontsize=0.12 * scale, fontweight="bold", color="#555555")  # fmt: skip
        return

    lower = 0.0
    for upper, label, colour in METSCORE_BANDS:
        top = min(upper, 1.0)
        # Outer band ring, with a small white gap between bands.
        ax.add_patch(
            Wedge((0, 0), 1.02, _angle(top) + 0.8, _angle(lower) - 0.8,
                  width=0.07, facecolor=colour, edgecolor=BAND_EDGE, linewidth=0.4)
        )  # fmt: skip
        middle = math.radians(_angle((lower + top) / 2))
        x, y = 1.09 * math.cos(middle), 1.09 * math.sin(middle)
        ha = "right" if x < -0.05 else "left" if x > 0.05 else "center"
        ax.text(x, y, label, ha=ha, va="bottom" if y > 0.5 else "center",
                fontsize=7.5)  # fmt: skip
        lower = top

    clipped = min(max(value, 0.0), 1.0)
    label, colour = metscore_band(value)
    if clipped > 0:
        ax.add_patch(
            Wedge((0, 0), _RING_RADIUS, _angle(clipped), 180, width=_RING_WIDTH,
                  facecolor=colour, edgecolor=BAND_EDGE, linewidth=0.4)
        )  # fmt: skip
    # Value: digits about 0.18 units high (y 0.24 to 0.42), clear of the
    # inner radius (0.66); band name below it, with a clear gap.
    ax.text(0, 0.33, f"{value:.2f}", ha="center", va="center",
            fontsize=0.25 * scale, fontweight="bold")  # fmt: skip
    ax.text(0, 0.06, label, ha="center", va="center", fontsize=0.13 * scale)
    ax.text(-0.75, -0.08, "Asymptomatic", ha="center", va="top", fontsize=7)
    ax.text(0.75, -0.08, "MetS", ha="center", va="top", fontsize=7)
