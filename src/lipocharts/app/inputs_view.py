"""Steps 1-3 of the page: data, age and sex, report options.

Everything is read, paired and validated by the API; this module only
collects what the user gives, passes it on and says what is still missing.
"""

from __future__ import annotations

import datetime as dt
import io
import zipfile
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from lipocharts.app import compute, state, ui
from lipocharts.app.settings import UPLOAD_LIMIT_MB
from lipocharts.app.ui import Check
from lipocharts.covariates import normalize_sex
from lipocharts.exceptions import MetscoreInputError
from lipocharts.inputs import (
    NO_LIPOPROTEINS,
    NO_METABOLITES,
    PAIRED,
    SAMPLE_ID,
    merge_metadata,
    read_bruker_uploads,
    table_template,
)
from lipocharts.io import csv_bytes, read_table
from lipocharts.metscore_adapter import missing_metscore_variables
from lipocharts.models import DEFAULT_MODEL_ID, list_models
from lipocharts.resources import (
    EXAMPLE_BRUKER_FILES,
    EXAMPLE_DATA_CSV,
    example_metadata,
)
from lipocharts.tabular import missing_input_variables

BRUKER = "Bruker XML reports"
TABLE = "Table (CSV or Excel)"
MODE_TEXT = {
    BRUKER: "The lipoprotein report (`lipo_results.xml`) of each sample and, "
    "for MetSCORE, its metabolite report (`plasma_quant_report.xml`).",
    TABLE: "One row per sample: the 112 lipoprotein variables (Bruker codes), "
    "age, sex and, for MetSCORE, the metabolites.",
}

PER_SAMPLE = "Per sample"
ASSUMED = "Assume one value for all samples (not measured)"
NO_ID = "(none: number the rows)"
#: Name passed as the age or sex column when the value is assumed instead.
_NOT_A_COLUMN = "\x00not a column"

SEXES = ("female", "male")
STATUS_LABELS = {
    PAIRED: "✓ paired",
    NO_METABOLITES: "no metabolite report",
    NO_LIPOPROTEINS: "no lipoprotein report",
}
EXAMPLES = {BRUKER: EXAMPLE_BRUKER_FILES, TABLE: (EXAMPLE_DATA_CSV,)}
EXAMPLE_ORIGIN = "de-identified real samples from the laboratory's cohort"
EXAMPLE_REPORTS_ZIP = "lipocharts_example_reports.zip"
TEMPLATE_CSV = "lipocharts_template.csv"
SEE_ABOVE = "see the message above"
WAITING = "waiting for the data"


@dataclass(frozen=True, slots=True)
class Request:
    """What to compute: arguments of `lipocharts.report.prepare_reports`."""

    data: pd.DataFrame
    arguments: dict[str, Any]
    report_date: dt.date
    logos: bool
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Draft:
    """What the user has given so far.

    ``request`` is set only when every check is ready.
    """

    checks: list[Check]
    request: Request | None = None


@dataclass(frozen=True, slots=True)
class _Prepared:
    """Data and arguments from step 1-2, with their checks."""

    checks: list[Check]
    data: pd.DataFrame | None = None
    arguments: dict[str, Any] | None = None
    parts: tuple[Any, ...] = ()


def render() -> Draft:
    """Show steps 1-3 and return what is ready and what is missing."""
    ui.step(1, "Data")
    mode = st.radio(
        "Input",
        [BRUKER, TABLE],
        horizontal=True,
        key=state.key("mode"),
        help="Bruker XML reports: the files of one or several samples, paired "
        "by sample name. Table: one CSV or Excel file with one row per sample.",
    )
    st.markdown(MODE_TEXT[mode])
    uploads = _uploads(mode)
    metscore = st.toggle(
        "Compute MetSCORE",
        value=True,
        key=state.key("metscore"),
        help="Needs the metabolite values: the metabolite columns of a table, "
        "or the metabolite report of each sample. Switch it off to make the "
        "reports without MetSCORE.",
    )
    if not uploads:
        return Draft(
            [
                Check("Data", "upload the files, or try the example", ready=False),
                Check("Age", WAITING, ready=False),
                Check("Sex", WAITING, ready=False),
            ]
        )
    if mode == BRUKER:
        prepared = _bruker(uploads, metscore)
    else:
        prepared = _table(uploads[0], metscore)
    if prepared.data is None or prepared.arguments is None:
        return Draft(prepared.checks)

    ui.step(3, "Report options")
    left, middle, right = st.columns(3)
    logos = left.toggle(
        "Logos in the PDF",
        value=True,
        key=state.key("logos"),
        help="Show the laboratory and CIC bioGUNE logos at the top of each PDF.",
    )
    report_date = middle.date_input(
        "Report date",
        value=dt.date.today(),
        key=state.key("date"),
        help="Date printed on each report.",
    )
    arguments = {**prepared.arguments, "model": _model(right)}
    if not all(check.ready for check in prepared.checks):
        return Draft(prepared.checks)
    return Draft(
        prepared.checks,
        Request(
            data=prepared.data,
            arguments=arguments,
            report_date=report_date,
            logos=logos,
            fingerprint=state.fingerprint(
                mode, *prepared.parts, metscore, sorted(arguments.items(), key=str)
            ),
        ),
    )


def _model(container: Any) -> str:
    models = list_models()
    if len(models) == 1:
        container.markdown(f"Reference model:  \n`{DEFAULT_MODEL_ID}`")
        return DEFAULT_MODEL_ID
    return container.selectbox(
        "Reference model",
        models,
        index=models.index(DEFAULT_MODEL_ID),
        key=state.key("model"),
        help="Reference tables used for the QPS.",
    )


# ---- Uploads and examples ----------------------------------------------------


def _example_key(mode: str) -> str:
    return state.key(f"example_{'bruker' if mode == BRUKER else 'table'}")


def _use_example(mode: str, use: bool) -> None:
    st.session_state[_example_key(mode)] = use


def _uploads(mode: str) -> list[tuple[str, bytes]]:
    """``(name, contents)`` of the uploaded files, or of the example files."""
    bruker = mode == BRUKER
    files = st.file_uploader(
        "Bruker XML reports, in any order" if bruker else "Table",
        type=["xml"] if bruker else ["csv", "xlsx"],
        accept_multiple_files=bruker,
        max_upload_size=UPLOAD_LIMIT_MB,
        key=state.key(f"files_{'bruker' if bruker else 'table'}"),
        on_change=_use_example,
        args=(mode, False),
        help=(
            "The XML files of all samples together, in any order "
            f"(up to {UPLOAD_LIMIT_MB} MB each). Reports of the same sample "
            "are paired by the sample name inside them."
            if bruker
            else f"CSV or Excel (.xlsx), up to {UPLOAD_LIMIT_MB} MB. Use the "
            "Bruker codes as column names: download the template for the "
            "exact names."
        ),
    )
    if files:
        files = files if bruker else [files]
        return [(f.name, f.getvalue()) for f in files]

    examples = EXAMPLES[mode]
    if st.session_state.get(_example_key(mode)):
        what = (
            f"the Bruker reports of {len(examples) // 2} samples"
            if bruker
            else ", ".join(e.name for e in examples)
        )
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(f"Using the example: {what} ({EXAMPLE_ORIGIN}).")
        right.button(
            "Stop using it",
            on_click=_use_example,
            args=(mode, False),
            width="stretch",
            help="Go back to uploading your own files.",
        )
        return [(e.name, e.read_bytes()) for e in examples]

    buttons = st.container(horizontal=True)
    buttons.button(
        "Try the example",
        on_click=_use_example,
        args=(mode, True),
        help=f"Load an example ({EXAMPLE_ORIGIN}) to see how the app works.",
    )
    if bruker:
        buttons.download_button(
            "Download the example reports (ZIP)",
            data=_examples_zip(examples),
            file_name=EXAMPLE_REPORTS_ZIP,
            mime="application/zip",
            on_click="ignore",
            help="The lipoprotein and metabolite reports of the example "
            "samples, to see the expected format.",
        )
    else:
        buttons.download_button(
            f"Download {examples[0].name}",
            data=examples[0].read_bytes(),
            file_name=examples[0].name,
            on_click="ignore",
            help="The example table, to see the expected format.",
        )
    if not bruker:
        buttons.download_button(
            "Download a table template",
            data=csv_bytes(table_template()),
            file_name=TEMPLATE_CSV,
            mime="text/csv",
            on_click="ignore",
            help="Empty table (CSV) with every column the report needs: "
            "sample_id, age, sex, the 112 lipoprotein variables and the "
            "metabolites for MetSCORE.",
        )
    return []


def _examples_zip(examples: tuple[Any, ...]) -> bytes:
    """The example files in a ZIP, with a fixed timestamp (same bytes always)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for example in examples:
            info = zipfile.ZipInfo(example.name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, example.read_bytes())
    return buffer.getvalue()


# ---- Bruker reports ------------------------------------------------------------


def _bruker(uploads: list[tuple[str, bytes]], metscore: bool) -> _Prepared:
    files_id = state.fingerprint(*(part for upload in uploads for part in upload))
    try:
        outcome = state.memo(
            "bruker",
            state.fingerprint(files_id, metscore),
            lambda: compute.call(read_bruker_uploads, uploads, metscore=metscore),
        )
    except Exception as error:
        ui.show_error("The files could not be read", error)
        return _Prepared(
            [
                Check("Data", f"the files could not be read: {SEE_ABOVE}", False),
                Check("Age", WAITING, ready=False),
                Check("Sex", WAITING, ready=False),
            ]
        )
    bruker = outcome.value
    for message in outcome.warnings:
        st.warning(ui.escape(message))
    st.dataframe(
        bruker.files.replace({"status": STATUS_LABELS}),
        hide_index=True,
        width="stretch",
        column_config={
            SAMPLE_ID: "Sample",
            "lipoprotein_report": "Lipoprotein report",
            "metabolite_report": "Metabolite report",
            "status": "Status",
        },
    )
    samples = len(bruker.data)
    checks = [Check("Data", f"{_count(samples)} from Bruker reports", ready=True)]
    metscore_values: Any = False
    if not metscore:
        checks.append(Check("MetSCORE", "switched off", ready=True))
    else:
        try:
            metscore_values = bruker.metscore_for_report()
        except MetscoreInputError as error:
            ui.show_error("MetSCORE cannot be computed", error)
            missing = int(bruker.metscore.isna().sum())
            text = (
                f"metabolite report missing for {_count(missing)} (add it, or "
                "switch off Compute MetSCORE)"
            )
            checks.append(Check("MetSCORE", text, ready=False))
        else:
            checks.append(
                Check("MetSCORE", "metabolite report of every sample", ready=True)
            )

    ui.step(2, "Age and sex")
    st.markdown("Bruker reports do not contain age and sex: give them for each sample.")
    left, right = st.columns(2)
    age_source = left.radio(
        "Age",
        [PER_SAMPLE, ASSUMED],
        key=state.key("age_source"),
        help="Per sample: type the age of each sample in the table below, or "
        "fill it from a metadata table. Assume: one age for all samples, only "
        "when it is not known; it is marked as ASSUMED in every output.",
    )
    sex_source = right.radio(
        "Sex",
        [PER_SAMPLE, ASSUMED],
        key=state.key("sex_source"),
        help="Per sample: choose the sex of each sample in the table below, or "
        "fill it from a metadata table. Assume: one sex for all samples, only "
        "when it is not known; it is marked as ASSUMED in every output.",
    )
    assume_age = _assumed_age(left) if age_source == ASSUMED else None
    assume_sex = _assumed_sex(right) if sex_source == ASSUMED else None

    per_sample = [
        name
        for name, source in (("age", age_source), ("sex", sex_source))
        if source == PER_SAMPLE
    ]
    covariates = None
    if per_sample:
        covariates = _covariates_editor(bruker.data[[SAMPLE_ID]], per_sample)
    checks += _covariate_checks(covariates, assume_age, assume_sex)
    if not all(check.ready for check in checks):
        return _Prepared(checks)
    try:
        data = (
            bruker.data
            if covariates is None
            else compute.call(merge_metadata, bruker.data, covariates).value
        )
    except Exception as error:
        ui.show_error("Problem with age or sex", error)
        return _Prepared(checks)
    arguments = {
        "id_column": SAMPLE_ID,
        "age_column": "age",
        "sex_column": "sex",
        "assume_age": assume_age,
        "assume_sex": assume_sex,
        "metscore": metscore_values,
    }
    return _Prepared(checks, data, arguments, (files_id, covariates))


def _covariate_checks(
    covariates: pd.DataFrame | None,
    assume_age: float | None,
    assume_sex: str | None,
) -> list[Check]:
    """Checks of age and sex in Bruker mode."""
    checks = []
    for name, assumed in (("age", assume_age), ("sex", assume_sex)):
        label = name.capitalize()
        if assumed is not None:
            text = f"assumed {assumed:g}" if name == "age" else f"assumed {assumed}"
            checks.append(Check(label, f"{text} for all samples", True, True))
        elif covariates is None:
            checks.append(Check(label, f"metadata table: {SEE_ABOVE}", False))
        else:
            checks.append(_missing_check(label, covariates[name]))
    return checks


def _missing_check(label: str, values: pd.Series, where: str = "") -> Check:
    """Ready if no value is missing (empty cells count as missing)."""
    missing = int(_is_missing(values).sum())
    if missing:
        return Check(label, f"missing for {_count(missing)}{where}", ready=False)
    return Check(label, f"given for every sample{where}", ready=True)


def _is_missing(values: pd.Series) -> pd.Series:
    blank = values.astype("string").str.strip().eq("").fillna(False)
    return values.isna() | blank


def _names(names: list[str], shown: int = 10) -> str:
    return ", ".join(names[:shown]) + (" ..." if len(names) > shown else "")


def _count(n: int) -> str:
    return f"{n} sample" + ("" if n == 1 else "s")


def _covariates_editor(ids: pd.DataFrame, columns: list[str]) -> pd.DataFrame | None:
    """Editable table of age and/or sex, optionally filled from a metadata table.

    Returns None when the metadata table cannot be used (the error is shown).
    """
    metadata = st.file_uploader(
        "Metadata table (optional): columns sample_id, age and sex",
        type=["csv", "xlsx"],
        max_upload_size=UPLOAD_LIMIT_MB,
        key=state.key("metadata"),
        help="CSV or Excel with one row per sample: sample_id (the sample name "
        "in the Bruker reports), age (years) and sex (female or male, or F or "
        "M). It fills the table below, which you can still edit.",
    )
    base = ids.assign(age=np.nan, sex=None)
    metadata_id = None
    if metadata is None and st.session_state.get(_example_key(BRUKER)):
        # The example reports have no age and sex: use those of the example.
        base = ids.merge(example_metadata(), on=SAMPLE_ID, how="left")
        metadata_id = "example"
        st.markdown("Filled in with the age and sex of the example samples.")
    if metadata is not None:
        contents = metadata.getvalue()
        metadata_id = state.fingerprint(metadata.name, contents)
        try:
            outcome = compute.call(
                lambda: _metadata_values(ids, contents, metadata.name)
            )
        except Exception as error:
            ui.show_error("The metadata table could not be used", error)
            return None
        for message in outcome.warnings:
            st.warning(ui.escape(message))
        base = outcome.value
    st.markdown("Age (years) and sex of each sample:")
    return st.data_editor(
        base[[SAMPLE_ID, *columns]],
        hide_index=True,
        width="stretch",
        disabled=[SAMPLE_ID],
        num_rows="fixed",
        key=state.key(f"covariates_{metadata_id}"),
        column_config={
            SAMPLE_ID: "Sample",
            "age": st.column_config.NumberColumn(
                "Age (years)", min_value=0, max_value=130, help="Age in years."
            ),
            "sex": st.column_config.SelectboxColumn(
                "Sex", options=SEXES, help="female or male."
            ),
        },
    )


def _metadata_values(ids: pd.DataFrame, contents: bytes, name: str) -> pd.DataFrame:
    """Age and sex from a metadata table; sex as ``female``/``male``."""
    merged = merge_metadata(
        ids, read_table(io.BytesIO(contents), name=name), source=name
    ).reindex(columns=[SAMPLE_ID, "age", "sex"])
    given = ~_is_missing(merged["sex"])
    sexes = pd.Series(None, index=merged.index, dtype=object)
    sexes[given] = normalize_sex(merged.loc[given, "sex"], merged.loc[given, SAMPLE_ID])
    return merged.assign(sex=sexes)


def _assumed_age(container: Any) -> float:
    age = container.number_input(
        "Assumed age (years)",
        min_value=0.0,
        max_value=130.0,
        value=40.0,
        step=1.0,
        key=state.key("assume_age"),
        help="Used for every sample instead of a measured age. The reference "
        "tables cover 20-90 years; outside that range the nearest age is used.",
    )
    container.warning(
        f"**Assumed age {age:g}** for every sample. It is marked as ASSUMED in "
        "all results and reports; the QPS depend on it."
    )
    return age


def _assumed_sex(container: Any) -> str:
    sex = container.radio(
        "Assumed sex",
        SEXES,
        horizontal=True,
        key=state.key("assume_sex"),
        help="Used for every sample instead of a recorded sex.",
    )
    container.warning(
        f"**Assumed sex {sex}** for every sample. It is marked as ASSUMED in "
        "all results and reports; the QPS depend on it."
    )
    return sex


# ---- Table ------------------------------------------------------------------------


def _table(upload: tuple[str, bytes], metscore: bool) -> _Prepared:
    name, contents = upload
    table_id = state.fingerprint(name, contents)
    try:
        table = state.memo(
            "table",
            table_id,
            lambda: compute.call(read_table, io.BytesIO(contents), name=name).value,
        )
    except Exception as error:
        ui.show_error("The table could not be read", error)
        return _Prepared(
            [
                Check("Data", f"the table could not be read: {SEE_ABOVE}", False),
                Check("Age", WAITING, ready=False),
                Check("Sex", WAITING, ready=False),
            ]
        )
    checks = [
        Check(
            "Data",
            f"{_count(len(table))}, {len(table.columns)} columns ({name})",
            ready=True,
        ),
        _variables_check(table),
        _metscore_check(table, metscore),
    ]

    ui.step(2, "Age and sex")
    columns = [str(c) for c in table.columns]
    left, middle, right = st.columns(3)
    id_column = left.selectbox(
        "Sample id column",
        [NO_ID, *columns],
        index=1 + columns.index(SAMPLE_ID) if SAMPLE_ID in columns else 0,
        key=state.key("id_column"),
        help="Column with the sample names used in the results and file "
        "names. Without one, rows are numbered.",
    )
    age_source = middle.selectbox(
        "Age column",
        [*columns, ASSUMED],
        index=columns.index("age") if "age" in columns else None,
        placeholder="Choose the age column",
        key=state.key("age_column"),
        help="Column with the age in years. If the table has none, choose "
        '"Assume one value for all samples".',
    )
    sex_source = right.selectbox(
        "Sex column",
        [*columns, ASSUMED],
        index=columns.index("sex") if "sex" in columns else None,
        placeholder="Choose the sex column",
        key=state.key("sex_column"),
        help="Column with the sex: female or male, or F or M (any letter case). "
        'If the table has none, choose "Assume one value for all samples".',
    )
    assume_age = _assumed_age(middle) if age_source == ASSUMED else None
    assume_sex = _assumed_sex(right) if sex_source == ASSUMED else None
    checks += [
        _column_check("Age", table, age_source, assume_age),
        _column_check("Sex", table, sex_source, assume_sex),
    ]
    if age_source is None or sex_source is None:
        return _Prepared(checks)
    arguments = {
        "id_column": None if id_column == NO_ID else id_column,
        "age_column": _NOT_A_COLUMN if age_source == ASSUMED else age_source,
        "sex_column": _NOT_A_COLUMN if sex_source == ASSUMED else sex_source,
        "assume_age": assume_age,
        "assume_sex": assume_sex,
        "metscore": metscore,
    }
    return _Prepared(checks, table, arguments, (table_id,))


def _variables_check(table: pd.DataFrame) -> Check:
    missing = missing_input_variables(table)
    if missing:
        return Check(
            "Lipoproteins",
            f"{len(missing)} variable(s) missing: {_names(missing)}",
            ready=False,
        )
    return Check("Lipoproteins", "every variable present", ready=True)


def _metscore_check(table: pd.DataFrame, metscore: bool) -> Check:
    if not metscore:
        return Check("MetSCORE", "switched off", ready=True)
    missing = missing_metscore_variables(table)
    if missing:
        return Check(
            "MetSCORE",
            f"{len(missing)} column(s) missing: {_names(missing)} (add them, "
            "or switch off Compute MetSCORE)",
            ready=False,
        )
    return Check("MetSCORE", "every metabolite column present", ready=True)


def _column_check(
    label: str, table: pd.DataFrame, source: str | None, assumed: Any
) -> Check:
    if source is None:
        return Check(label, f"choose the {label.lower()} column", ready=False)
    if source == ASSUMED:
        text = f"assumed {assumed:g}" if label == "Age" else f"assumed {assumed}"
        return Check(label, f"{text} for all samples", ready=True, assumed=True)
    return _missing_check(label, table[source], where=f" (column {source})")
