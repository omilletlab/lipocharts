"""Report panels as separate figures, for display on screen.

Each panel is drawn by the same function as on the report page (see
`lipocharts.report.figures`), so screen and PDF show the same content.
"""

from __future__ import annotations

from collections.abc import Mapping

from matplotlib.figure import Figure

from lipocharts.report.figures import (
    draw_calculated,
    draw_heatmap,
    draw_metscore,
)


def heatmap_figure(values: Mapping[str, float], qps: Mapping[str, float]) -> Figure:
    """Lipoprotein heatmap with its colour bar (fill = QPS, label = value).

    Parameters
    ----------
    values, qps
        Values and QPS by variable code (`ReportSample.values` and
        `ReportSample.qps`).
    """
    figure = Figure(figsize=(8.5, 8.5), layout="constrained")
    heatmap_ax, colorbar_ax = figure.subplots(2, 1, height_ratios=(1, 0.022))
    draw_heatmap(heatmap_ax, colorbar_ax, values, qps)
    return figure


def calculated_figure(values: Mapping[str, float], qps: Mapping[str, float]) -> Figure:
    """Calculated parameters (Apo-B/Apo-A1, LDL/HDL, log2 HD/LD-LDL).

    Parameters
    ----------
    values, qps
        As in `heatmap_figure`.
    """
    figure = Figure(figsize=(3.4, 1.5), layout="constrained")
    draw_calculated(figure.subplots(), values, qps)
    return figure


def metscore_figure(value: float | None) -> Figure:
    """MetSCORE gauge with its bands.

    The explanatory note of the PDF is not included: on screen it is shown as
    text (`lipocharts.report.figures.METSCORE_DESCRIPTION`).

    Parameters
    ----------
    value
        MetSCORE (0-1), or None if not computed.
    """
    # The gauge keeps its aspect ratio (1.47 high for 3.1 wide in data
    # units): the figure height is chosen so it fills its axes.
    figure = Figure(figsize=(4.6, 2.1))
    draw_metscore(figure.add_axes((0.02, 0, 0.96, 1)), value)
    return figure
