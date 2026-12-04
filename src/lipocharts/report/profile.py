"""Individual QPS profile figure (legacy ``plot_individual_qps_profile``)."""

from __future__ import annotations

from collections.abc import Mapping

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

#: Particle classes from largest (VLDL-1) to smallest (HDL-4).
SIZE_ORDER = (
    "V1", "V2", "V3", "V4", "V5", "ID",
    "L1", "L2", "L3", "L4", "L5", "L6",
    "H1", "H2", "H3", "H4",
)  # fmt: skip

#: Components: (code suffix, label, colour, marker, line style). Okabe-Ito colours.
COMPONENTS = (
    ("A1", "Apo-A1", "#0072B2", "o", "-"),
    ("A2", "Apo-A2", "#E69F00", "^", "-"),
    ("AB", "Apo-B", "#009E73", "s", "-"),
    ("TG", "Triglycerides", "#D55E00", "D", "--"),
    ("CH", "Cholesterol", "#CC79A7", "*", "--"),
    ("FC", "Free Cholesterol", "#56B4E9", "X", "--"),
    ("PL", "Phospholipids", "#000000", "P", "--"),
)
RATIO_STYLE = ("Ratio", "#666666", "h")

#: Summary panel: category -> variable codes.
SUMMARY = (
    ("VLDL", ("VLCH", "VLTG", "VLAB")),
    ("IDL", ("IDCH", "IDTG", "IDAB")),
    ("LDL", ("LDCH", "LDTG", "LDAB")),
    ("HDL", ("HDCH", "HDTG", "HDA1", "HDA2")),
    ("TOTAL", ("TPCH", "TPTG", "TPAB", "TPA1", "TPA2")),
    ("ABA1", ("ABA1",)),
    ("LDHD", ("LDHD",)),
)
RATIOS = ("ABA1", "LDHD")


def _bands(ax: Axes) -> None:
    ax.axhspan(0, 0.25, color="#0072B2", alpha=0.08, linewidth=0)
    ax.axhspan(0.75, 1, color="#E69F00", alpha=0.10, linewidth=0)
    ax.axhline(0.5, color="#666666", linestyle=":", linewidth=0.8)
    ax.set_ylim(-0.03, 1.03)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
    ax.grid(axis="y", color="#dddddd", linewidth=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def profile_figure(sample_id: str, qps: Mapping[str, float], note: str = "") -> Figure:
    """Build the profile figure (12 x 5 inches).

    Parameters
    ----------
    sample_id
        Shown in the subtitle.
    qps
        QPS by variable code.
    note
        Extra subtitle text (e.g. assumed age and sex).
    """
    figure = Figure(figsize=(12, 5), layout="constrained")
    gradient_ax, summary_ax = figure.subplots(1, 2, width_ratios=(1.5, 1), sharey=True)

    # Panel A: QPS along particle size, one line per component.
    for suffix, label, colour, marker, style in COMPONENTS:
        xs = [i for i, prefix in enumerate(SIZE_ORDER) if prefix + suffix in qps]
        if not xs:
            continue
        ys = [qps[SIZE_ORDER[i] + suffix] for i in xs]
        gradient_ax.plot(
            xs, ys, color=colour, marker=marker, linestyle=style,
            linewidth=1, markersize=6, label=label,
        )  # fmt: skip
    _bands(gradient_ax)
    gradient_ax.set_xticks(range(len(SIZE_ORDER)), SIZE_ORDER)
    gradient_ax.set_xlabel("Particle class (largest to smallest)", fontweight="bold")
    gradient_ax.set_ylabel("Quantile position score (QPS)", fontweight="bold")
    gradient_ax.set_title("Detailed subfraction gradient", fontweight="bold")

    # Panel B: totals per lipoprotein class and ratios.
    categories = [name for name, _ in SUMMARY]
    for suffix, _label, colour, marker, _ in COMPONENTS:
        points = [
            (i, qps[code])
            for i, (_, codes) in enumerate(SUMMARY)
            for code in codes
            if code.endswith(suffix) and code not in RATIOS and code in qps
        ]
        if points:
            xs, ys = zip(*points, strict=True)
            summary_ax.plot(
                xs, ys, color=colour, marker=marker, linestyle="--",
                linewidth=0.8, markersize=7, alpha=0.9,
            )  # fmt: skip
    ratio_label, ratio_colour, ratio_marker = RATIO_STYLE
    for i, (name, _) in enumerate(SUMMARY):
        if name in RATIOS and name in qps:
            summary_ax.plot(
                [i], [qps[name]], color=ratio_colour, marker=ratio_marker,
                linestyle="none", markersize=8,
            )  # fmt: skip
    _bands(summary_ax)
    summary_ax.set_xticks(range(len(categories)), categories)
    summary_ax.set_xlabel("Lipoprotein class and ratios", fontweight="bold")
    summary_ax.set_title("Structural summary", fontweight="bold")

    handles = [
        Line2D([], [], color=c, marker=m, linestyle=s, label=label)
        for _, label, c, m, s in COMPONENTS
    ]
    handles.append(
        Line2D([], [], color=ratio_colour, marker=ratio_marker, linestyle="none",
               label=ratio_label)
    )  # fmt: skip
    figure.legend(
        handles=handles, loc="outside lower center", ncols=len(handles), frameon=False
    )
    subtitle = f"Sample: {sample_id}" + (f"  |  {note}" if note else "")
    figure.suptitle(f"Individual QPS profile\n{subtitle}", fontweight="bold")
    return figure
