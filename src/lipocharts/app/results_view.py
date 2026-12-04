"""Compute button and results: summary, per-sample view and downloads."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

import pandas as pd
import streamlit as st

from lipocharts.app import compute, state, ui
from lipocharts.app.inputs_view import Draft, Request
from lipocharts.app.settings import ZIP_MAX_SAMPLES
from lipocharts.io import csv_bytes
from lipocharts.report import (
    REPORT_TITLE,
    RESULTS_CSV,
    RenderedReport,
    ReportBatch,
    ReportSample,
    calculated_figure,
    heatmap_figure,
    metscore_figure,
    prepare_reports,
    render_report,
    report_paths,
    reports_zip,
    sample_profile_figure,
    sample_table,
)
from lipocharts.report.figures import (
    CALCULATED_CAPTION,
    METSCORE_CAPTION,
    NOTES,
    NOTES_TITLE,
    REFERENCES,
    metscore_band,
)


@dataclass(frozen=True, slots=True)
class Results:
    """Computed results and the inputs they belong to."""

    fingerprint: str
    batch: ReportBatch
    warnings: tuple[str, ...]


def render(draft: Draft) -> None:
    """Show the checklist, the Compute button and, once computed, the results."""
    ui.step(4, "Compute")
    checks, button = st.columns([3, 1], vertical_alignment="center")
    with checks:
        ui.checklist(draft.checks)
    clicked = button.button(
        "Compute",
        type="primary",
        key=state.key("compute"),
        width="stretch",
        disabled=draft.request is None,
        help="Compute the QPS and MetSCORE of every sample and prepare the "
        "reports. Available once everything in the list is ready.",
    )
    request = draft.request
    if request is None:
        return
    if clicked:
        state.put("results", None)
        try:
            with st.spinner("Computing..."):
                outcome = compute.call(
                    prepare_reports, request.data, **request.arguments
                )
        except Exception as error:
            ui.show_error("The results could not be computed", error)
            return
        state.put(
            "results", Results(request.fingerprint, outcome.value, outcome.warnings)
        )
        state.put("rendered", {})
    results: Results | None = state.get("results")
    if results is None:
        return
    if results.fingerprint != request.fingerprint:
        st.info("The inputs have changed: press Compute to update the results.")
        return
    _show(results, request)


def _show(results: Results, request: Request) -> None:
    batch = results.batch
    ui.step(5, "Results", anchor=RESULTS_ANCHOR)
    ui.show_warnings(results.warnings, expanded=False)
    several = len(batch.samples) > 1
    # The table is the sample selector: exactly one row is always selected
    # (the first by default) and the sample shown below follows it. A click on
    # any cell selects its row (`_select_row_of_cell`).
    table_key = state.key("results_table")
    event = st.dataframe(
        _summary(batch.samples),
        hide_index=True,
        width="stretch",
        key=table_key,
        on_select=partial(_select_row_of_cell, table_key) if several else "ignore",
        selection_mode=["single-row-required", "single-cell"],
    )
    if several:
        st.markdown(f":gray[{TABLE_HINT}]")

    left, right = st.columns(2)
    left.download_button(
        "Download results (CSV)",
        data=csv_bytes(batch.table),
        file_name=RESULTS_CSV,
        mime="text/csv",
        on_click="ignore",
        width="stretch",
        help="One row per sample: the QPS of every variable, age and sex as "
        "used (with the ASSUMED flags), the model and MetSCORE.",
    )
    if several:
        _zip_download(right, results, request)

    rows = event.selection.rows if several else []
    index = selected_row(rows, len(batch.samples))
    if several:
        _navigator(table_key, batch.samples, index)
    _sample(batch.samples[index], results, request)


#: Anchors of the results table and of the sample view, for the navigator.
RESULTS_ANCHOR = "results"
SAMPLE_ANCHOR = "sample"

#: Under the results table, when it has several samples.
TABLE_HINT = (
    "Click a sample in the table to see it below. To find a sample, use the "
    "search icon at the top right of the table, or click a column name to "
    "sort. The side panel moves between samples without scrolling back here."
)


def _select(table_key: str, row: int) -> None:
    """Select one row of the results table (and no cell)."""
    st.session_state[table_key] = {
        "selection": {"rows": [row], "columns": [], "cells": []}
    }


def row_of_clicked_cell(cells: list[tuple[int, str]]) -> int | None:
    """Row of a clicked cell, or None when no cell is selected."""
    return cells[0][0] if cells else None


def _select_row_of_cell(table_key: str) -> None:
    """A click on any cell selects its whole row and clears the cell."""
    row = row_of_clicked_cell(st.session_state[table_key]["selection"]["cells"])
    if row is not None:
        _select(table_key, row)


def _navigator(table_key: str, samples: list[ReportSample], index: int) -> None:
    """Side panel: the sample shown, previous/next, and links to the views.

    It stays in view while scrolling. Previous and next follow the order of
    the input table, and they move the table's selection too, so both agree.
    """
    with st.sidebar:
        st.markdown(
            f"**Sample {index + 1} of {len(samples)}**  \n"
            f"{ui.escape(samples[index].sample_id)}"
        )
        previous, following = st.columns(2)
        previous.button(
            "Previous",
            icon=":material/chevron_left:",
            disabled=index == 0,
            on_click=_select,
            args=(table_key, index - 1),
            width="stretch",
            help="Show the previous sample of the table.",
        )
        following.button(
            "Next",
            icon=":material/chevron_right:",
            icon_position="right",
            disabled=index == len(samples) - 1,
            on_click=_select,
            args=(table_key, index + 1),
            width="stretch",
            help="Show the next sample of the table.",
        )
        st.markdown(
            f"[:material/arrow_upward: Results table](#{RESULTS_ANCHOR})  \n"
            f"[:material/arrow_downward: Sample view](#{SAMPLE_ANCHOR})"
        )


def selected_row(rows: list[int], n_rows: int) -> int:
    """Position of the sample to show: the selected row, else the first.

    The table keeps one row selected, so ``rows`` normally has one position;
    an empty or out-of-range selection (e.g. from older results) falls back
    to the first row.
    """
    if rows and 0 <= rows[0] < n_rows:
        return rows[0]
    return 0


def _summary(samples: list[ReportSample]) -> pd.DataFrame:
    """One row per sample, for display."""
    return pd.DataFrame(
        {
            "Sample": [s.sample_id for s in samples],
            "Sex": [s.sex + (" (assumed)" if s.sex_assumed else "") for s in samples],
            "Age": [
                f"{s.age:g}"
                + (" (assumed)" if s.age_assumed else "")
                + (f" (tables for {s.age_used})" if s.age_clamped else "")
                for s in samples
            ],
            "MetSCORE": [
                "not computed" if s.metscore is None
                else f"{s.metscore:.2f} ({metscore_band(s.metscore)[0]})"
                for s in samples
            ],
        }
    )  # fmt: skip


def _zip_download(container, results: Results, request: Request) -> None:
    """The ZIP of all reports, in two steps: prepare (with progress), download.

    Making the ZIP takes about a second per sample, so it is a step of its
    own with a progress bar (a deferred download would show only a spinner).
    Once it is ready, a message says so and the button becomes the download.
    """
    n_samples = len(results.batch.samples)
    if n_samples > ZIP_MAX_SAMPLES:
        container.button(
            "Prepare all reports (ZIP)",
            disabled=True,
            width="stretch",
            help=f"Available for up to {ZIP_MAX_SAMPLES} samples.",
        )
        st.markdown(
            f":gray[The ZIP of all reports is available for up to "
            f"{ZIP_MAX_SAMPLES} samples; this batch has {n_samples}. Download "
            "the reports one by one, or make them all on your computer with "
            "the command line (`lipocharts report`), which writes them to a "
            "folder.]"
        )
        return
    key = state.fingerprint(results.fingerprint, request.report_date, request.logos)
    stored = state.get("zip")
    if stored is not None and stored[0] == key:
        archive = stored[1]
        container.download_button(
            "Download all reports (ZIP)",
            data=archive,
            file_name="lipocharts_reports.zip",
            mime="application/zip",
            on_click="ignore",
            type="primary",
            icon=":material/download:",
            width="stretch",
            help="Save the ZIP prepared above: the report (PDF) and QPS profile "
            "(PNG and SVG) of every sample, and the results table.",
        )
        st.success(
            f"**The ZIP is ready** ({n_samples} reports, "
            f"{len(archive) / 1e6:.1f} MB). Click **Download all reports "
            "(ZIP)** to save it.",
            icon=":material/check_circle:",
        )
        return
    if container.button(
        "Prepare all reports (ZIP)",
        icon=":material/folder_zip:",
        width="stretch",
        help="Step 1 of 2: make one ZIP with the report and QPS profile of "
        "every sample and the results table. It takes about a second per "
        "sample, with a progress bar. Step 2: this button becomes *Download "
        "all reports (ZIP)*.",
    ):
        bar = st.progress(0.0, text=f"Preparing reports: 0 of {n_samples}")

        def show(done: int, total: int) -> None:
            bar.progress(done / total, text=f"Preparing reports: {done} of {total}")

        archive = compute.call(
            reports_zip,
            results.batch,
            report_date=request.report_date,
            logos=request.logos,
            progress=show,
        ).value
        state.put("zip", (key, archive))
        st.rerun()


def _sample(sample: ReportSample, results: Results, request: Request) -> None:
    st.subheader(f"Sample {sample.sample_id}", anchor=SAMPLE_ANCHOR)
    for line in sample.warnings_text():
        st.warning(ui.escape(line))

    figures = state.memo(
        "figures",
        state.fingerprint(results.fingerprint, sample.sample_id),
        lambda: {
            "heatmap": compute.png(heatmap_figure, sample.values, sample.qps),
            "calculated": compute.png(calculated_figure, sample.values, sample.qps),
            "metscore": compute.png(metscore_figure, sample.metscore),
            "profile": compute.png(sample_profile_figure, sample),
        },
    )
    report_tab, profile_tab, table_tab = st.tabs(["Report", "QPS profile", "QPS table"])
    with report_tab:
        st.image(figures["heatmap"], width="stretch")
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown("**Calculated parameters**")
            st.image(figures["calculated"], width=360)
            st.caption(CALCULATED_CAPTION)
        with right:
            st.markdown("**MetSCORE**")
            st.image(figures["metscore"], width="stretch")
            st.caption(METSCORE_CAPTION)
        st.divider()
        st.caption(f"**{NOTES_TITLE}**  \n" + "  \n".join(NOTES))
        st.caption("  \n".join(REFERENCES))
    with profile_tab:
        st.image(figures["profile"], width="stretch")
    with table_tab:
        st.dataframe(
            sample_table(sample),
            hide_index=True,
            width="stretch",
            column_config={
                "code": "Code",
                "label": "Variable",
                "group": "Group",
                "unit": "Unit",
                "value": st.column_config.NumberColumn("Value", format="%.4g"),
                "qps": st.column_config.ProgressColumn(
                    "QPS", min_value=0, max_value=1, format="%.2f"
                ),
            },
        )

    rendered = _rendered(sample, results, request)
    names = report_paths(sample.sample_id, ".")
    left, right = st.columns(2)
    left.download_button(
        "Download report (PDF)",
        data=rendered.pdf,
        file_name=names.pdf.name,
        mime="application/pdf",
        on_click="ignore",
        width="stretch",
        help=f"The {REPORT_TITLE} of this sample (one A4 page).",
    )
    right.download_button(
        "Download QPS profile (PNG)",
        data=rendered.profile_png,
        file_name=names.profile_png.name,
        mime="image/png",
        on_click="ignore",
        width="stretch",
        help="The individual QPS profile of this sample (300 dpi).",
    )


def _rendered(
    sample: ReportSample, results: Results, request: Request
) -> RenderedReport:
    """PDF and profile of a sample, rendered once per sample and options."""
    store: dict[str, RenderedReport] = state.get("rendered") or {}
    key = state.fingerprint(
        results.fingerprint, sample.sample_id, request.report_date, request.logos
    )
    if key not in store:
        store[key] = compute.call(
            render_report,
            sample,
            report_date=request.report_date,
            logos=request.logos,
        ).value
        state.put("rendered", store)
    return store[key]
