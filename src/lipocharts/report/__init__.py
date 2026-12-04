"""Per-sample report: A4 PDF page and individual QPS profile (PNG and SVG).

The report shows, for one sample, the quantile position scores (QPS) of the
113 phase-1 variables and MetSCORE (computed by the ``metscore`` package). It
is not a cardiovascular risk estimate.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import warnings
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import matplotlib
import matplotlib.image as mpimg
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.transforms import Bbox

from lipocharts.exceptions import LipochartsWarning, MetscoreInputError
from lipocharts.io import csv_bytes
from lipocharts.metscore_adapter import METSCORE_COLUMN, metscore_from_table
from lipocharts.models import ReferenceModel
from lipocharts.report.figures import (
    CALCULATED_CAPTION,
    METSCORE_CAPTION,
    NOTES,
    NOTES_TITLE,
    REFERENCES,
    draw_calculated,
    draw_heatmap,
    draw_metscore,
)
from lipocharts.report.panels import calculated_figure, heatmap_figure, metscore_figure
from lipocharts.report.profile import profile_figure
from lipocharts.tabular import missing_input_variables, score_frames, score_table
from lipocharts.variables import load_variables

__all__ = [
    "APP_NAME",
    "REPORT_TITLE",
    "RESULTS_CSV",
    "RenderedReport",
    "ReportBatch",
    "ReportFiles",
    "ReportSample",
    "calculated_figure",
    "heatmap_figure",
    "make_reports",
    "metscore_figure",
    "prepare_report_samples",
    "prepare_reports",
    "render_report",
    "report_figure",
    "reports_zip",
    "sample_profile_figure",
    "sample_table",
    "write_report",
    "write_reports",
]

A4_INCHES = (8.27, 11.69)
#: Name shown to users (the package and the command are ``lipocharts``).
APP_NAME = "LipoCharts"
#: Title of the per-sample report.
REPORT_TITLE = "Metabolic Health Report"
REFERENCE = "Conde R, Gil-Redondo R, et al. eBioMedicine 2025;122:106021."
ASSETS = files("lipocharts.report") / "assets"
#: Logo of the laboratory (rendered from lab-logo.svg by scripts/render_logo.py).
LAB_LOGO = "lab-logo.png"
#: Logo of the research centre the laboratory belongs to.
CENTRE_LOGO = "cicbiogune-brta.png"
#: Name of the results table inside the ZIP made by `reports_zip`.
RESULTS_CSV = "lipocharts_results.csv"
#: Fixed timestamp of the ZIP entries, so the same reports give the same ZIP.
_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)

# Deterministic SVG output (element ids).
matplotlib.rcParams["svg.hashsalt"] = "lipocharts"


@dataclass(frozen=True, slots=True)
class ReportSample:
    """Everything needed to draw the report of one sample.

    Attributes
    ----------
    sample_id
        Sample identifier.
    sex
        ``"female"`` or ``"male"``.
    sex_assumed, age_assumed
        Whether sex or age were assumed rather than given.
    age
        Age given (or assumed), in years.
    age_used
        Integer age of the reference tables used.
    age_clamped
        Whether the age was outside the model range and limited to it.
    age_range
        ``(age_min, age_max)`` of the model.
    values
        Values by variable code (including derived ones).
    qps
        QPS by variable code.
    metscore
        MetSCORE, or None if not computed.
    model_id
        Reference model id.
    """

    sample_id: str
    sex: str
    sex_assumed: bool
    age: float
    age_used: int
    age_clamped: bool
    age_assumed: bool
    age_range: tuple[int, int]
    values: Mapping[str, float]
    qps: Mapping[str, float]
    metscore: float | None
    model_id: str

    def warnings_text(self) -> list[str]:
        """Lines for the visible banner: assumed values and clamped age."""
        lines = []
        assumed = []
        if self.age_assumed:
            assumed.append(f"age {self.age:g}")
        if self.sex_assumed:
            assumed.append(f"sex {self.sex}")
        if assumed:
            lines.append(
                f"ASSUMED VALUES, not measured: {' and '.join(assumed)}. "
                "The QPS depend on them."
            )
        if self.age_clamped:
            low, high = self.age_range
            lines.append(
                f"Age {self.age:g} is outside the reference range {low}-{high}: "
                f"reference tables for age {self.age_used} were used."
            )
        return lines


@dataclass(frozen=True, slots=True)
class ReportFiles:
    """Files written for one sample.

    Attributes
    ----------
    sample_id : str
        Sample identifier.
    pdf : pathlib.Path
        The report, ``<id>_report.pdf`` (one A4 page).
    profile_png, profile_svg : pathlib.Path
        The QPS profile, ``<id>_qps_profile.png`` (300 dpi) and ``.svg``.
    """

    sample_id: str
    pdf: Path
    profile_png: Path
    profile_svg: Path


@dataclass(frozen=True, slots=True)
class RenderedReport:
    """Report of one sample rendered in memory (file contents as bytes).

    Attributes
    ----------
    sample_id : str
        Sample identifier.
    pdf : bytes
        The PDF report.
    profile_png, profile_svg : bytes
        The QPS profile as PNG (300 dpi) and SVG.
    """

    sample_id: str
    pdf: bytes
    profile_png: bytes
    profile_svg: bytes


@dataclass(frozen=True, slots=True)
class ReportBatch:
    """Prepared samples and their results table.

    Attributes
    ----------
    samples
        One `ReportSample` per input row.
    table
        The output of `lipocharts.score` for the same input (with the id
        column, if any, and ``model_id``), plus a ``MetSCORE`` column when
        MetSCORE was computed.
    """

    samples: list[ReportSample]
    table: pd.DataFrame


def prepare_reports(
    data: pd.DataFrame,
    *,
    id_column: str | None = None,
    age_column: str = "age",
    sex_column: str = "sex",
    assume_age: float | None = None,
    assume_sex: str | None = None,
    metscore: bool | pd.Series = True,
    model: ReferenceModel | str | None = None,
) -> ReportBatch:
    """Validate the input and compute everything the reports need.

    The same as `prepare_report_samples`, plus the results table.

    Parameters
    ----------
    data
        One row per sample, as for `lipocharts.score`, with all 113 phase-1
        variables (``LDL5_LDL2`` may be derived from ``L5PN`` and ``L2PN``).
    id_column, age_column, sex_column, assume_age, assume_sex, model
        As in `lipocharts.score`.
    metscore
        True (default): compute MetSCORE from the table (15 metabolites and 7
        lipoproteins); an error is raised if they are missing. A Series
        (aligned with ``data``) gives precomputed values. False: no MetSCORE;
        the report says "MetSCORE not computed". Use False when the
        metabolite values are not available.

    Returns
    -------
    ReportBatch

    Raises
    ------
    MetscoreInputError
        If MetSCORE is requested (``metscore=True``) but its inputs are
        missing or incomplete; pass ``metscore=False`` to make the reports
        without MetSCORE. A subclass of ValueError.
    ValueError
        If phase-1 variables are missing (the message lists the input
        variables to add, see `lipocharts.missing_input_variables`), sample ids
        are repeated, or any error raised by `lipocharts.score`.
    """
    # Name the input columns to add (a derived variable is computed).
    missing = missing_input_variables(data, model=model)
    if missing:
        raise ValueError(
            f"The report needs all phase-1 variables; {len(missing)} input "
            f"variable(s) missing: {', '.join(missing)}."
        )
    scored = score_frames(
        data,
        id_column=id_column,
        age_column=age_column,
        sex_column=sex_column,
        assume_age=assume_age,
        assume_sex=assume_sex,
        model=model,
    )
    ids = [str(i) for i in scored.ids]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise ValueError(f"Repeated sample ids: {', '.join(repeated)}.")

    metscore_values = _metscore_values(data, metscore, ids)
    model_used = scored.model
    samples = []
    for position, index in enumerate(data.index):
        covariates = scored.covariates.loc[index]
        value = None if metscore_values is None else float(metscore_values.loc[index])
        samples.append(
            ReportSample(
                sample_id=ids[position],
                sex=str(covariates["sex"]),
                sex_assumed=bool(covariates["sex_assumed"]),
                age=float(covariates["age"]),
                age_used=int(covariates["age_used"]),
                age_clamped=bool(covariates["age_clamped"]),
                age_assumed=bool(covariates["age_assumed"]),
                age_range=(model_used.age_min, model_used.age_max),
                # ScoredData.values is a DataFrame attribute, not pandas .values.
                values=scored.values.loc[index].astype(float).to_dict(),  # noqa: PD011
                qps=scored.qps.loc[index].astype(float).to_dict(),
                metscore=value,
                model_id=model_used.model_id,
            )
        )
    table = score_table(data, scored, id_column=id_column, include_model_id=True)
    if metscore_values is not None:
        table[METSCORE_COLUMN] = metscore_values.astype(float)
    return ReportBatch(samples=samples, table=table)


def prepare_report_samples(
    data: pd.DataFrame,
    *,
    id_column: str | None = None,
    age_column: str = "age",
    sex_column: str = "sex",
    assume_age: float | None = None,
    assume_sex: str | None = None,
    metscore: bool | pd.Series = True,
    model: ReferenceModel | str | None = None,
) -> list[ReportSample]:
    """Validate the input and compute everything the reports need.

    Parameters
    ----------
    data
        One row per sample, as for `lipocharts.score`, with all 113 phase-1
        variables (``LDL5_LDL2`` may be derived from ``L5PN`` and ``L2PN``).
    id_column, age_column, sex_column, assume_age, assume_sex, model
        As in `lipocharts.score`.
    metscore
        True (default): compute MetSCORE from the table (15 metabolites and 7
        lipoproteins); an error is raised if they are missing. A Series
        (aligned with ``data``) gives precomputed values. False: no MetSCORE;
        the report says "MetSCORE not computed". Use False when the
        metabolite values are not available.

    Returns
    -------
    list of ReportSample

    Raises
    ------
    MetscoreInputError, ValueError
        As in `prepare_reports`.
    """
    return prepare_reports(
        data,
        id_column=id_column,
        age_column=age_column,
        sex_column=sex_column,
        assume_age=assume_age,
        assume_sex=assume_sex,
        metscore=metscore,
        model=model,
    ).samples


def _metscore_values(
    data: pd.DataFrame, metscore: bool | pd.Series, ids: Sequence[str]
) -> pd.Series | None:
    if metscore is False:
        return None
    if isinstance(metscore, pd.Series):
        values = metscore.reindex(data.index)
    else:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", LipochartsWarning)
                values = metscore_from_table(data, ids=ids)
        except ValueError as exc:
            raise MetscoreInputError(str(exc)) from exc
    incomplete = [i for i, v in zip(ids, values, strict=True) if pd.isna(v)]
    if incomplete:
        raise MetscoreInputError(
            f"MetSCORE could not be computed for {len(incomplete)} sample(s) "
            f"(missing input values): {', '.join(incomplete)}."
        )
    return values


#: Page margins (figure fractions): content spans LEFT..RIGHT.
LEFT, RIGHT = 0.07, 0.93
GAP = 0.012  # vertical gap between blocks
#: Logo heights, chosen so both logos carry a similar visual weight: the
#: laboratory logo is detailed and compact, the CIC bioGUNE one a wide wordmark.
LAB_LOGO_HEIGHT = 0.052  # about 0.61 in
CENTRE_LOGO_HEIGHT = 0.034  # about 0.40 in


def _logo_image(name: str) -> np.ndarray:
    """Logo as an RGBA array, trimmed to its visible (non-transparent) area."""
    image = mpimg.imread(io.BytesIO((ASSETS / name).read_bytes()), format="png")
    visible = image[..., 3] > 0
    rows, cols = np.where(visible.any(axis=1))[0], np.where(visible.any(axis=0))[0]
    return image[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]


def _add_logo(
    figure: Figure, name: str, middle: float, height: float, *, right: bool
) -> None:
    """Place a logo vertically centred on ``middle``, at the left or right margin.

    ``interpolation="none"`` makes vector backends (PDF) embed the image at
    its native resolution instead of resampling it to the figure dpi.
    """
    image = _logo_image(name)
    page_w, page_h = A4_INCHES
    width = height * page_h / page_w * image.shape[1] / image.shape[0]
    x0 = RIGHT - width if right else LEFT
    ax = figure.add_axes((x0, middle - height / 2, width, height))
    ax.imshow(image, interpolation="none")
    ax.set_axis_off()


def _bbox(artist, renderer) -> Bbox:
    """Window extent of an artist in figure fractions."""
    figure = artist.get_figure()
    extent = (
        artist.get_tightbbox(renderer)
        if isinstance(artist, Axes)
        else artist.get_window_extent(renderer)
    )
    return extent.transformed(figure.transFigure.inverted())


def report_figure(
    sample: ReportSample,
    *,
    report_date: dt.date | None = None,
    logos: bool = True,
) -> Figure:
    """Build the A4 report page of one sample.

    The page is laid out from top to bottom, measuring the text: a letterhead
    (logos, title, rule), the sample data, the warning banner (only when there
    is something to warn about), and the heatmap, which takes the remaining
    height and spans the content margins (labels included). Calculated
    parameters, the literature note and MetSCORE sit at the bottom.

    Parameters
    ----------
    sample
        Prepared sample (see `prepare_report_samples`).
    report_date
        Date shown in the header (default: today).
    logos
        Show the letterhead logos: the laboratory's on the left and CIC
        bioGUNE's (the centre it belongs to) on the right.
    """
    from lipocharts import __version__

    figure = Figure(figsize=A4_INCHES)
    renderer = FigureCanvasAgg(figure).get_renderer()

    # Letterhead.
    top = 0.975
    if logos:
        band = max(LAB_LOGO_HEIGHT, CENTRE_LOGO_HEIGHT)
        middle = top - band / 2
        _add_logo(figure, LAB_LOGO, middle, LAB_LOGO_HEIGHT, right=False)
        _add_logo(figure, CENTRE_LOGO, middle, CENTRE_LOGO_HEIGHT, right=True)
        top -= band + GAP
    title = figure.text(0.5, top, REPORT_TITLE, ha="center", va="top",
                        fontsize=18, fontweight="bold")  # fmt: skip
    rule_y = _bbox(title, renderer).y0 - GAP
    figure.add_artist(
        Line2D([LEFT, RIGHT], [rule_y, rule_y], color="#9a9a9a", linewidth=0.6)
    )

    # Sample data: labels in bold, values in normal weight.
    sex = sample.sex + (" (assumed)" if sample.sex_assumed else "")
    age = f"{sample.age:g}" + (" (assumed)" if sample.age_assumed else "")
    if sample.age_clamped:
        age += f" (reference tables for age {sample.age_used})"
    date = (report_date or dt.date.today()).isoformat()
    rows = (("Sample ID", sample.sample_id), ("Sex", sex), ("Age", age),
            ("Report date", date))  # fmt: skip
    y = rule_y - 1.5 * GAP
    for label, value in rows:
        text = figure.text(LEFT, y, f"{label}:", ha="left", va="top", fontsize=10,
                           fontweight="bold")  # fmt: skip
        figure.text(LEFT + 0.13, y, value, ha="left", va="top", fontsize=10)
        y = _bbox(text, renderer).y0 - 0.006
    cursor = y - GAP

    # Warning banner, only when needed.
    banner = sample.warnings_text()
    if banner:
        text = figure.text(
            0.5, cursor - 0.006, "\n".join(banner),
            ha="center", va="top", fontsize=8.5, color="#8A3300", linespacing=1.4,
            bbox={"boxstyle": "round,pad=0.5", "facecolor": "#FFF3E0",
                  "edgecolor": "#D55E00", "linewidth": 1},
        )  # fmt: skip
        # The box extends 0.5 font sizes (pad) beyond the text.
        pad = 0.5 * text.get_fontsize() / 72 / A4_INCHES[1]
        cursor = _bbox(text, renderer).y0 - pad - GAP

    # Heatmap: fill the space down to the colour bar; span LEFT..RIGHT.
    heatmap_bottom = 0.348
    heatmap_ax = figure.add_axes((0.2, heatmap_bottom, 0.7, cursor - heatmap_bottom))
    colorbar_ax = figure.add_axes((0.25, 0.318, 0.6, 0.011))
    draw_heatmap(heatmap_ax, colorbar_ax, sample.values, sample.qps)
    box, outer = heatmap_ax.get_position(), _bbox(heatmap_ax, renderer)
    label_width, header_height = box.x0 - outer.x0, outer.y1 - box.y1
    grid_left = LEFT + label_width
    heatmap_ax.set_position(
        (grid_left, heatmap_bottom, RIGHT - grid_left,
         cursor - header_height - heatmap_bottom)
    )  # fmt: skip
    colorbar_ax.set_position((grid_left, 0.318, RIGHT - grid_left, 0.011))

    # Bottom row: two panels, each with its title centred over it.
    headings_y = 0.256
    metscore_left = 0.53
    tiles_bottom, caption_y, notes_rule_y = 0.163, 0.141, 0.121
    calculated_ax = figure.add_axes((0.25, tiles_bottom, 0.12, 0.081))
    draw_calculated(calculated_ax, sample.values, sample.qps)
    box, outer = calculated_ax.get_position(), _bbox(calculated_ax, renderer)
    calculated_ax.set_position(
        (LEFT + box.x0 - outer.x0, tiles_bottom, 0.12,
         headings_y - 0.012 - tiles_bottom)
    )  # fmt: skip
    block_middle = (LEFT + calculated_ax.get_position().x1) / 2  # labels + tiles
    figure.text(block_middle, headings_y, "Calculated parameters", ha="center",
                va="bottom", fontsize=10, fontweight="bold")  # fmt: skip
    metscore_middle = (metscore_left + RIGHT) / 2
    figure.text(metscore_middle, headings_y, "MetSCORE", ha="center", va="bottom",
                fontsize=10, fontweight="bold")  # fmt: skip
    metscore_ax = figure.add_axes(
        (metscore_left, 0.15, RIGHT - metscore_left, headings_y - 0.006 - 0.15)
    )
    metscore_ax.set_anchor("N")  # gauge right under its title
    draw_metscore(metscore_ax, sample.metscore)

    # One caption per panel, on the same line, flush with the page margins.
    captions = [
        figure.text(x, caption_y, text, ha=ha, va="top", fontsize=7)
        for x, ha, text in ((LEFT, "left", CALCULATED_CAPTION),
                            (RIGHT, "right", METSCORE_CAPTION))
    ]  # fmt: skip
    left_box, right_box = (_bbox(c, renderer) for c in captions)
    if left_box.x1 >= right_box.x0:
        raise RuntimeError("The panel captions do not fit side by side.")

    # Full-width notes and numbered references.
    figure.add_artist(Line2D([LEFT, RIGHT], [notes_rule_y] * 2,
                             color="#9a9a9a", linewidth=0.6))  # fmt: skip
    y = notes_rule_y - 0.005
    for line in (NOTES_TITLE, *NOTES, *REFERENCES):
        text = figure.text(LEFT, y, line, ha="left", va="top", fontsize=6,
                           fontweight="bold" if line == NOTES_TITLE else "normal",
                           color="#555555" if line in REFERENCES
                           else "black")  # fmt: skip
        if _bbox(text, renderer).x1 > RIGHT:
            raise RuntimeError("A report note is wider than the page margins.")
        y -= 0.0108 if line == NOTES[-1] else 0.0096
    if y < 0.037:
        raise RuntimeError("The report notes overlap the footer.")

    figure.text(
        0.5, 0.015,
        "Quantile positions in an age- and sex-specific reference population "
        f"(model {sample.model_id}; {APP_NAME} {__version__}).\n"
        f"Reference: {REFERENCE} "
        "This report is not a cardiovascular risk estimate.",
        ha="center", va="bottom", fontsize=6, color="#555555", linespacing=1.4,
    )  # fmt: skip
    return figure


def _profile_note(sample: ReportSample) -> str:
    notes = []
    if sample.age_assumed or sample.sex_assumed:
        notes.append("assumed: " + ", ".join(
            text for flag, text in (
                (sample.age_assumed, f"age {sample.age:g}"),
                (sample.sex_assumed, f"sex {sample.sex}"),
            ) if flag
        ))  # fmt: skip
    if sample.age_clamped:
        notes.append(f"age {sample.age:g} outside range, tables for {sample.age_used}")
    return "; ".join(notes)


def sample_profile_figure(sample: ReportSample) -> Figure:
    """QPS profile of a sample, noting assumed values and a clamped age.

    Parameters
    ----------
    sample
        Prepared sample (see `prepare_reports`).

    Returns
    -------
    matplotlib.figure.Figure
        The figure saved as ``<id>_qps_profile.png`` and ``.svg``.
    """
    return profile_figure(sample.sample_id, sample.qps, _profile_note(sample))


def sample_table(sample: ReportSample) -> pd.DataFrame:
    """Values and QPS of a sample, one row per variable.

    Parameters
    ----------
    sample
        Prepared sample (see `prepare_reports`).

    Returns
    -------
    pandas.DataFrame
        Columns ``code``, ``label``, ``group``, ``unit``, ``value`` and
        ``qps``, in the order of the variable dictionary.
    """
    values = sample.values  # noqa: PD011 (a mapping, not pandas .values)
    rows = [
        (v.code, v.label, v.group, v.unit, values.get(v.code, np.nan),
         sample.qps[v.code])
        for v in load_variables().values()
        if v.code in sample.qps
    ]  # fmt: skip
    return pd.DataFrame(
        rows, columns=["code", "label", "group", "unit", "value", "qps"]
    )


def _figure_bytes(figure: Figure, **savefig_kwargs) -> bytes:
    buffer = io.BytesIO()
    figure.savefig(buffer, **savefig_kwargs)
    return buffer.getvalue()


def render_report(
    sample: ReportSample,
    *,
    report_date: dt.date | None = None,
    logos: bool = True,
) -> RenderedReport:
    """Render the PDF report and the profile (PNG, 300 dpi, and SVG) in memory.

    `write_report` writes exactly these bytes.

    Parameters
    ----------
    sample
        Prepared sample (see `prepare_reports`).
    report_date, logos
        As in `report_figure`.
    """
    page = report_figure(sample, report_date=report_date, logos=logos)
    pdf = _figure_bytes(
        page,
        format="pdf",
        metadata={"Title": f"{REPORT_TITLE}: {sample.sample_id}",
                  "CreationDate": None, "ModDate": None},
    )  # fmt: skip
    profile = sample_profile_figure(sample)
    return RenderedReport(
        sample_id=sample.sample_id,
        pdf=pdf,
        profile_png=_figure_bytes(profile, format="png", dpi=300),
        profile_svg=_figure_bytes(profile, format="svg", metadata={"Date": None}),
    )


def reports_zip(
    batch: ReportBatch,
    *,
    report_date: dt.date | None = None,
    logos: bool = True,
    progress: Callable[[int, int], object] | None = None,
) -> bytes:
    """All reports of a batch and its results table, as a ZIP file in memory.

    The ZIP holds, per sample, the files `write_reports` would write (same
    names), and the results table as ``lipocharts_results.csv``. Entries
    have a fixed timestamp, so the same input gives the same ZIP.

    Parameters
    ----------
    batch
        Prepared samples (see `prepare_reports`).
    report_date, logos
        As in `report_figure`.
    progress
        Called as ``progress(done, total)`` after each sample is rendered
        (e.g. to update a progress bar). Rendering takes about a second per
        sample.

    Raises
    ------
    ValueError
        If several samples map to the same file name.
    """
    planned = _planned_files(batch.samples, Path())
    total = len(batch.samples)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for done, (sample, paths) in enumerate(
            zip(batch.samples, planned, strict=True), start=1
        ):
            rendered = render_report(sample, report_date=report_date, logos=logos)
            for path, contents in (
                (paths.pdf, rendered.pdf),
                (paths.profile_png, rendered.profile_png),
                (paths.profile_svg, rendered.profile_svg),
            ):
                _add_to_zip(archive, path.name, contents)
            if progress is not None:
                progress(done, total)
        _add_to_zip(archive, RESULTS_CSV, csv_bytes(batch.table))
    return buffer.getvalue()


def _add_to_zip(archive: zipfile.ZipFile, name: str, contents: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=_ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(info, contents)


def _file_stem(sample_id: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", sample_id).strip("._")
    return stem or "sample"


def report_paths(sample_id: str, output_dir: str | Path) -> ReportFiles:
    """Paths of the files written for a sample."""
    directory = Path(output_dir)
    stem = _file_stem(sample_id)
    return ReportFiles(
        sample_id=sample_id,
        pdf=directory / f"{stem}_report.pdf",
        profile_png=directory / f"{stem}_qps_profile.png",
        profile_svg=directory / f"{stem}_qps_profile.svg",
    )


def write_report(
    sample: ReportSample,
    output_dir: str | Path,
    *,
    report_date: dt.date | None = None,
    logos: bool = True,
    overwrite: bool = False,
) -> ReportFiles:
    """Write the PDF report and the profile (PNG, 300 dpi, and SVG).

    Parameters
    ----------
    sample
        Prepared sample (see `prepare_report_samples`).
    output_dir
        Directory for the files; created if needed.
    report_date, logos
        As in `report_figure`.
    overwrite
        Replace existing files.

    Returns
    -------
    ReportFiles
        Paths of the files written.

    Raises
    ------
    FileExistsError
        If a file exists and ``overwrite`` is False.
    """
    paths = report_paths(sample.sample_id, output_dir)
    _check_free([paths], overwrite)
    rendered = render_report(sample, report_date=report_date, logos=logos)
    paths.pdf.parent.mkdir(parents=True, exist_ok=True)
    paths.pdf.write_bytes(rendered.pdf)
    paths.profile_png.write_bytes(rendered.profile_png)
    paths.profile_svg.write_bytes(rendered.profile_svg)
    return paths


def make_reports(
    data: pd.DataFrame,
    output_dir: str | Path,
    *,
    id_column: str | None = None,
    age_column: str = "age",
    sex_column: str = "sex",
    assume_age: float | None = None,
    assume_sex: str | None = None,
    metscore: bool | pd.Series = True,
    model: ReferenceModel | str | None = None,
    report_date: dt.date | None = None,
    logos: bool = True,
    overwrite: bool = False,
) -> list[ReportFiles]:
    """Write one report (PDF + profile PNG/SVG) per sample.

    The Python equivalent of ``lipocharts report``. Everything is validated
    before any file is written; existing files are not replaced unless
    ``overwrite`` is True.

    Parameters
    ----------
    data
        One row per sample, as for `lipocharts.score`, with all 113 phase-1
        variables (``LDL5_LDL2`` may be derived from ``L5PN`` and ``L2PN``)
        and, unless ``metscore`` is False, the MetSCORE inputs.
    output_dir
        Directory for the files; created if needed.
    id_column, age_column, sex_column, assume_age, assume_sex, model
        As in `lipocharts.score`.
    metscore
        As in `prepare_reports`: True computes MetSCORE from ``data``, a
        Series gives precomputed values, False leaves it out.
    report_date
        Date shown in the report (default: today).
    logos
        Show the letterhead logos.
    overwrite
        Replace existing files.

    Returns
    -------
    list of ReportFiles
        Paths of the files written, one entry per sample, in input order.

    Raises
    ------
    MetscoreInputError
        If MetSCORE is requested but its inputs are missing or incomplete.
    ValueError
        If phase-1 variables are missing, sample ids are repeated, or any
        error raised by `lipocharts.score`.
    FileExistsError
        If a file exists and ``overwrite`` is False.

    Examples
    --------
    >>> import tempfile
    >>> import pandas as pd
    >>> from lipocharts.report import make_reports
    >>> from lipocharts.resources import EXAMPLE_DATA_CSV
    >>> data = pd.read_csv(EXAMPLE_DATA_CSV).head(1)
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     files = make_reports(data, folder, id_column="sample_id")
    ...     [path.suffix for path in (files[0].pdf, files[0].profile_png)]
    ['.pdf', '.png']
    """
    samples = prepare_report_samples(
        data,
        id_column=id_column,
        age_column=age_column,
        sex_column=sex_column,
        assume_age=assume_age,
        assume_sex=assume_sex,
        metscore=metscore,
        model=model,
    )
    return write_reports(
        samples, output_dir, report_date=report_date, logos=logos, overwrite=overwrite
    )


def write_reports(
    samples: Sequence[ReportSample],
    output_dir: str | Path,
    *,
    report_date: dt.date | None = None,
    logos: bool = True,
    overwrite: bool = False,
) -> list[ReportFiles]:
    """Write the reports of prepared samples (see `prepare_report_samples`).

    File names are checked first (no two samples may map to the same file;
    existing files are not replaced unless ``overwrite``), then all files
    are written.

    Parameters
    ----------
    samples
        Prepared samples.
    output_dir, report_date, logos, overwrite
        As in `write_report`.

    Returns
    -------
    list of ReportFiles
        Paths of the files written, one entry per sample.

    Raises
    ------
    ValueError
        If several samples map to the same file name.
    FileExistsError
        If a file exists and ``overwrite`` is False.
    """
    planned = _planned_files(samples, output_dir)
    _check_free(planned, overwrite)
    return [
        write_report(
            s, output_dir, report_date=report_date, logos=logos, overwrite=True
        )
        for s in samples
    ]


def _planned_files(
    samples: Sequence[ReportSample], output_dir: str | Path
) -> list[ReportFiles]:
    """File names of each sample; an error if two samples share them."""
    planned = [report_paths(s.sample_id, output_dir) for s in samples]
    stems = [p.pdf for p in planned]
    clashes = sorted({str(p) for p in stems if stems.count(p) > 1})
    if clashes:
        raise ValueError(f"Several samples map to the same file: {', '.join(clashes)}.")
    return planned


def _check_free(planned: Sequence[ReportFiles], overwrite: bool) -> None:
    if overwrite:
        return
    existing = [
        str(path)
        for files in planned
        for path in (files.pdf, files.profile_png, files.profile_svg)
        if path.exists()
    ]
    if existing:
        raise FileExistsError(f"Report files already exist: {', '.join(existing)}.")
