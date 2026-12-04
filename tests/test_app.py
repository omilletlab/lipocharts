"""Tests for the Streamlit app (AppTest), its settings and its launcher."""

import io
import json
import re
import subprocess
import tomllib
import zipfile
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest

from lipocharts.app import launcher, results_view
from lipocharts.app.settings import (
    APP_OPTIONS,
    LOCAL_OPTIONS,
    PRIMARY_COLOR,
    UPLOAD_LIMIT_MB,
)
from lipocharts.app.ui import (
    CENTRE_URL,
    LAB_URL,
    METSCORE_HINT,
    PRIVACY_NOTE,
    REFERENCES,
    TOP_SPACE_CSS,
    header_html,
)
from lipocharts.cli import main
from lipocharts.inputs import table_template
from lipocharts.report import APP_NAME, REPORT_TITLE
from lipocharts.report.figures import CALCULATED_CAPTION, NOTES
from lipocharts.resources import (
    EXAMPLE_BRUKER_FILES,
    EXAMPLE_BRUKER_SAMPLES,
    EXAMPLE_DATA_CSV,
    EXAMPLE_LIPOPROTEINS_XML,
    EXAMPLE_METABOLITES_XML,
    example_metadata,
)

ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "src" / "lipocharts" / "app"
LIPO_XML = Path(str(EXAMPLE_LIPOPROTEINS_XML))
META_XML = Path(str(EXAMPLE_METABOLITES_XML))
ASSUMED = "Assume one value for all samples (not measured)"


@pytest.fixture
def app() -> AppTest:
    at = AppTest.from_file(str(launcher.APP_FILE), default_timeout=120)
    at.run()
    assert not at.exception
    return at


def _button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def _compute(at: AppTest) -> AppTest:
    _button(at, "Compute").click().run()
    assert not at.exception
    return at


def _downloads(at: AppTest) -> list[str]:
    return [d.label for d in at.get("download_button")]


# ---- Page ------------------------------------------------------------------------


def _checklist(at: AppTest) -> dict[str, str]:
    """Checklist lines next to Compute: label -> line."""
    lines = [
        m.value for m in at.markdown if re.match(r":(red|green|orange)\[", m.value)
    ]
    return {re.search(r"\*\*(\w+):\*\*", line)[1]: line for line in lines}


def _ready(line: str) -> bool:
    return not line.startswith(":red[")


def _header_text() -> str:
    """Visible text of the header band (tags and styles removed)."""
    body = re.sub(r"<style>.*?</style>", "", header_html(), flags=re.DOTALL)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()


def test_starts_with_header_and_privacy_note(app: AppTest) -> None:
    (band,) = app.get("html")
    assert band.proto.body == header_html()
    assert app.info[0].value == PRIVACY_NOTE
    links = re.findall(r'<a [^>]*href="([^"]+)"', header_html())
    assert links == [LAB_URL, CENTRE_URL]
    assert not app.error
    assert _button(app, "Compute").disabled  # nothing to compute yet
    assert not any(_ready(line) for line in _checklist(app).values())


def test_header_shows_name_subtitle_and_logos() -> None:
    text = _header_text()
    assert text.startswith(f"{APP_NAME[:4]} {APP_NAME[4:]} {REPORT_TITLE} ")
    assert header_html().count('<img src="data:image/') == 2
    assert header_html().count('target="_blank"') == 2


def test_wordmark_spells_the_app_name() -> None:
    name = re.search(r'<h1 class="lc-name">(.*?)</h1>', header_html())[1]
    assert re.sub(r"<[^>]+>", "", name) == APP_NAME


def test_references_link_their_doi(app: AppTest) -> None:
    for reference in REFERENCES:
        doi = re.search(r"\[doi:(\S+)\]\(https://doi\.org/(\S+)\)", reference)
        assert doi is not None and doi[1] == doi[2]
        assert reference in [m.value for m in app.markdown]


def test_table_example(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    _button(app, "Try the example").click().run()
    assert app.toggle(key="metscore_0").value is True  # it has the metabolites
    assert all(_ready(line) for line in _checklist(app).values())
    _compute(app)
    assert not app.error
    assert [s.value for s in app.subheader][-1] == "Sample sample_001"
    samples = len(pd.read_csv(EXAMPLE_DATA_CSV))
    table = _results_table(app)
    assert len(table.value) == samples
    # The table is the sample selector: one row always selected (a click on a
    # cell selects its row), no dropdown.
    assert set(_selection_modes(table)) == {"SINGLE_ROW_REQUIRED", "SINGLE_CELL"}
    assert results_view.TABLE_HINT in [m.value.strip(":gray[]") for m in app.markdown]
    assert not [s for s in app.selectbox if s.label == "Sample"]
    summary = table.value
    assert summary["MetSCORE"].str.fullmatch(r"0\.\d\d \(\w+( \w+)?\)").all()
    assert {"Download results (CSV)", "Download report (PDF)"} <= set(_downloads(app))
    # The ZIP: prepare (with progress), then the button becomes the download.
    _button(app, "Prepare all reports (ZIP)").click().run()
    assert not app.exception
    assert "Download all reports (ZIP)" in _downloads(app)
    assert "Prepare all reports (ZIP)" not in [b.label for b in app.button]
    assert app.success and "The ZIP is ready" in app.success[0].value
    assert len(app.tabs) == 3
    captions = [c.value for c in app.caption]
    assert CALCULATED_CAPTION in captions
    assert any(all(note in c for note in NOTES) for c in captions)


def _results_table(at: AppTest):
    return next(d for d in at.dataframe if "MetSCORE" in d.value.columns)


def _selection_modes(table) -> list[str]:
    enum = table.proto.DESCRIPTOR.fields_by_name["selection_mode"].enum_type
    return [enum.values_by_number[mode].name for mode in table.proto.selection_mode]


def test_side_panel_moves_between_samples(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    _button(app, "Try the example").click().run()
    _compute(app)
    buttons = {b.label: b for b in app.sidebar.button}
    assert buttons["Previous"].disabled
    buttons["Next"].click().run()
    assert [s.value for s in app.subheader][-1] == "Sample sample_002"
    assert "Sample 2 of 10" in app.sidebar.markdown[0].value
    # The table's selection follows, so the table and the view agree.
    assert app.session_state["results_table_0"]["selection"]["rows"] == [1]


@pytest.mark.parametrize(
    ("cells", "expected"), [([(4, "MetSCORE")], 4), ([(0, "Sample")], 0), ([], None)]
)
def test_a_clicked_cell_selects_its_row(
    cells: list[tuple[int, str]], expected: int | None
) -> None:
    assert results_view.row_of_clicked_cell(cells) == expected


@pytest.mark.parametrize(
    ("rows", "expected"), [([3], 3), ([], 0), ([10], 0), ([-1], 0), ([0], 0)]
)
def test_selected_row_falls_back_to_the_first(rows: list[int], expected: int) -> None:
    assert results_view.selected_row(rows, 10) == expected


def test_zip_is_limited_to_a_maximum_of_samples(app: AppTest, monkeypatch) -> None:
    monkeypatch.setattr(results_view, "ZIP_MAX_SAMPLES", 5)
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    _button(app, "Try the example").click().run()
    _compute(app)
    (button,) = [b for b in app.button if b.label == "Prepare all reports (ZIP)"]
    assert button.disabled
    assert any("up to 5 samples" in m.value for m in app.markdown)


def test_bruker_example(app: AppTest) -> None:
    (download,) = [
        d for d in app.get("download_button") if d.proto.label.endswith("(ZIP)")
    ]
    assert download.proto.help
    _button(app, "Try the example").click().run()
    assert not app.error
    status = app.dataframe[0].value
    assert list(status["sample_id"]) == list(EXAMPLE_BRUKER_SAMPLES)
    assert set(status["status"]) == {"✓ paired"}


def test_bruker_example_zip_has_every_report() -> None:
    from lipocharts.app.inputs_view import _examples_zip

    archive = _examples_zip(EXAMPLE_BRUKER_FILES)
    assert archive == _examples_zip(EXAMPLE_BRUKER_FILES)  # deterministic
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        assert opened.namelist() == [f.name for f in EXAMPLE_BRUKER_FILES]


def test_table_template_download(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    (template,) = [
        d for d in app.get("download_button") if d.proto.label.endswith("template")
    ]
    assert template.proto.help


def test_bruker_upload_with_metadata(app: AppTest) -> None:
    app.file_uploader[0].set_value(
        [(p.name, p.read_bytes(), "text/xml") for p in (META_XML, LIPO_XML)]
    ).run()
    assert not app.error
    status = app.dataframe[0].value
    assert list(status["status"]) == ["✓ paired"]
    assert not _ready(_checklist(app)["Age"])
    metadata = pd.DataFrame({"sample_id": ["sample_001"], "age": [40], "sex": ["M"]})
    app.file_uploader[1].set_value(
        ("meta.csv", metadata.to_csv(index=False).encode(), "text/csv")
    ).run()
    assert all(_ready(line) for line in _checklist(app).values())
    _compute(app)
    assert not app.error
    assert not app.warning  # nothing assumed
    summary = next(d.value for d in app.dataframe if "MetSCORE" in d.value.columns)
    assert summary.loc[0, "Sex"] == "male" and summary.loc[0, "Age"] == "40"
    assert len(app.sidebar.button) == 0  # one sample: no side panel
    assert re.fullmatch(r"0\.\d\d \(\w+( \w+)?\)", summary.loc[0, "MetSCORE"])


def test_metadata_sex_is_a_choice(app: AppTest) -> None:
    _button(app, "Try the example").click().run()
    (editor,) = [d for d in app.dataframe if d.proto.editing_mode]
    sex = json.loads(editor.proto.columns)["sex"]
    assert sex["type_config"] == {"type": "selectbox", "options": ["female", "male"]}
    metadata = pd.DataFrame(
        {
            "sample_id": list(EXAMPLE_BRUKER_SAMPLES),
            "age": [None, 40, 50],
            "sex": ["f", "M", "male"],
        }
    )
    app.file_uploader[1].set_value(
        ("meta.csv", metadata.to_csv(index=False).encode(), "text/csv")
    ).run()
    checks = _checklist(app)
    assert "missing for 1 sample" in checks["Age"] and not _ready(checks["Age"])
    assert _ready(checks["Sex"])  # "f" read as female
    assert _button(app, "Compute").disabled


def test_bruker_example_runs_in_one_click(app: AppTest) -> None:
    _button(app, "Try the example").click().run()
    (editor,) = [d for d in app.dataframe if d.proto.editing_mode]
    assert editor.value.equals(example_metadata())  # age and sex filled in
    assert all(_ready(line) for line in _checklist(app).values())
    _compute(app)
    assert not app.error and not app.warning
    summary = next(d.value for d in app.dataframe if "MetSCORE" in d.value.columns)
    assert list(summary["Sample"]) == list(EXAMPLE_BRUKER_SAMPLES)


def test_bruker_assumed_values_are_marked(app: AppTest) -> None:
    _button(app, "Try the example").click().run()
    app.radio(key="age_source_0").set_value(ASSUMED).run()
    app.radio(key="sex_source_0").set_value(ASSUMED).run()
    checks = _checklist(app)
    assert checks["Age"].startswith(":orange[") and "assumed 40" in checks["Age"]
    _compute(app)
    warnings = [w.value for w in app.warning]
    assert any(w.startswith("ASSUMED VALUES") for w in warnings)


def test_missing_metabolite_report_gives_app_hint(app: AppTest) -> None:
    app.file_uploader[0].set_value((LIPO_XML.name, LIPO_XML.read_bytes(), "text/xml"))
    app.run()
    (error,) = app.error
    assert "missing for: sample\\_001" in error.value
    assert METSCORE_HINT in error.value
    assert "missing for 1 sample" in _checklist(app)["MetSCORE"]
    assert _button(app, "Compute").disabled
    app.toggle(key="metscore_0").set_value(False).run()
    assert not app.error
    assert _ready(_checklist(app)["MetSCORE"])


def test_table_without_metabolites_is_in_the_checklist(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    columns = list(table_template(metscore=False).columns)
    data = _csv(pd.read_csv(EXAMPLE_DATA_CSV)[columns])
    app.file_uploader[0].set_value(("data.csv", data, "text/csv")).run()
    line = _checklist(app)["MetSCORE"]
    assert "15 column(s) missing: Alanine" in line and not _ready(line)
    assert "switch off Compute MetSCORE" in line
    assert _button(app, "Compute").disabled
    app.toggle(key="metscore_0").set_value(False).run()
    assert not _button(app, "Compute").disabled


def test_missing_variables_are_in_the_checklist(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    table = pd.read_csv(EXAMPLE_DATA_CSV).drop(columns="L2PN")
    app.file_uploader[0].set_value(("t.csv", _csv(table), "text/csv")).run()
    app.toggle(key="metscore_0").set_value(False).run()
    line = _checklist(app)["Lipoproteins"]
    # Only input columns: LDL5_LDL2 is computed from L5PN and L2PN.
    assert line.endswith("1 variable(s) missing: L2PN")
    assert _button(app, "Compute").disabled


def test_input_errors_are_shown(app: AppTest) -> None:
    app.radio(key="mode_0").set_value("Table (CSV or Excel)").run()
    table = pd.read_csv(EXAMPLE_DATA_CSV)
    table.loc[1, "sex"] = "X"
    app.file_uploader[0].set_value(("t.csv", _csv(table), "text/csv")).run()
    app.toggle(key="metscore_0").set_value(False).run()
    _compute(app)
    (error,) = app.error
    assert "The results could not be computed" in error.value
    assert "Unrecognised or missing sex" in error.value


@pytest.mark.parametrize("mode", ["Bruker XML reports", "Table (CSV or Excel)"])
def test_every_control_has_help(app: AppTest, mode: str) -> None:
    app.radio(key="mode_0").set_value(mode).run()
    _button(app, "Try the example").click().run()
    for name in ("age", "sex"):
        if mode.startswith("Bruker"):
            app.radio(key=f"{name}_source_0").set_value(ASSUMED).run()
        else:
            app.selectbox(key=f"{name}_column_0").set_value(ASSUMED).run()
    _compute(app)
    kinds = (
        "button", "download_button", "radio", "toggle", "selectbox",
        "number_input", "date_input", "file_uploader",
    )  # fmt: skip
    controls = [element for kind in kinds for element in app.get(kind)]
    assert len(controls) >= 14
    assert [c.proto.label for c in controls if not c.proto.help] == []


def test_start_again_forgets_everything(app: AppTest) -> None:
    _button(app, "Try the example").click().run()
    _button(app, "Start again").click().run()
    assert _button(app, "Compute").disabled
    assert "Try the example" in [b.label for b in app.button]


def _csv(table: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    table.to_csv(buffer, index=False)
    return buffer.getvalue()


# ---- Settings and deployment files ---------------------------------------------


def test_root_config_matches_settings() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    flat = {
        f"{section}.{name}": value
        for section, options in config.items()
        for name, value in options.items()
    }
    assert flat == dict(APP_OPTIONS)
    assert APP_OPTIONS["server.maxUploadSize"] == UPLOAD_LIMIT_MB


def test_requirements_pin_metscore_as_pyproject() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    (metscore,) = [
        d for d in pyproject["project"]["dependencies"] if d.startswith("metscore")
    ]
    assert re.fullmatch(r"metscore @ git\+https://\S+@[0-9a-f]{40}", metscore)
    lines = [
        line
        for line in (APP_DIR / "requirements.txt").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    assert lines == [metscore, ".[app]"]


def test_no_shared_streamlit_caches() -> None:
    for path in APP_DIR.glob("*.py"):
        used = re.search(r"@st\.cache|st\.cache\w*\(", path.read_text())
        assert used is None, path.name


def test_css_is_limited_to_the_header_band() -> None:
    """Own CSS: the header band's rules, plus one documented page rule."""
    source = "".join(p.read_text() for p in APP_DIR.glob("*.py"))
    assert source.count("<style>") == 1
    assert "unsafe_allow_html" not in source
    assert "unsafe_allow_javascript" not in source
    css = re.search(r"<style>(.*?)</style>", header_html(), re.DOTALL)[1]
    css = css.replace(TOP_SPACE_CSS, "")
    selectors = re.findall(r"([^{}]+)\{[^{}]*\}", css)
    assert selectors
    assert all(sel.strip().startswith(".lc-header") for sel in selectors)


def test_app_texts_do_not_call_the_examples_synthetic() -> None:
    source = "".join(p.read_text() for p in APP_DIR.glob("*.py")).lower()
    assert "synthetic" not in source and "not real data" not in source


def test_theme_options_pass_as_flags() -> None:
    theme = {k: v for k, v in APP_OPTIONS.items() if k.startswith("theme.")}
    assert theme["theme.primaryColor"] == PRIMARY_COLOR
    assert all(isinstance(v, str | int | bool) for v in theme.values())


def test_every_uploader_has_the_size_limit() -> None:
    source = "".join(p.read_text() for p in APP_DIR.glob("*.py"))
    assert source.count("st.file_uploader(") == source.count(
        "max_upload_size=UPLOAD_LIMIT_MB"
    )


# ---- Launcher ----------------------------------------------------------------------


def test_launcher_command() -> None:
    command = launcher.command()
    assert command[1:5] == ["-m", "streamlit", "run", str(launcher.APP_FILE)]
    assert f"--server.maxUploadSize={UPLOAD_LIMIT_MB}" in command
    assert "--browser.gatherUsageStats=false" in command
    assert "--server.address=localhost" in command
    assert f"--theme.primaryColor={PRIMARY_COLOR}" in command
    assert len(command) == 5 + len(APP_OPTIONS) + len(LOCAL_OPTIONS)


def test_cli_gui_runs_the_launcher(monkeypatch) -> None:
    calls = []

    def fake_run(command, check):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(launcher.subprocess, "run", fake_run)
    assert main(["gui"]) == 0
    assert calls == [launcher.command()]


def test_cli_gui_without_streamlit(monkeypatch, capsys) -> None:
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(SystemExit) as caught:
        main(["gui"])
    assert caught.value.code == 2
    assert "'app' extra" in capsys.readouterr().err
