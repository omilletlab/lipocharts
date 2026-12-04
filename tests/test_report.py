"""Smoke tests for the report (no pixel or checksum comparisons)."""

import datetime as dt
import io
from pathlib import Path

import matplotlib.image as mpimg
import pandas as pd
import pytest
from matplotlib.text import Text
from pypdf import PdfReader

from lipocharts.cli import METSCORE_HINT, main
from lipocharts.exceptions import MetscoreInputError
from lipocharts.inputs import table_template
from lipocharts.report import (
    make_reports,
    prepare_report_samples,
    prepare_reports,
    render_report,
    report_figure,
    reports_zip,
    write_report,
)
from lipocharts.report.figures import _text_colour, metscore_band
from lipocharts.report.layout import heatmap_layout
from lipocharts.resources import (
    EXAMPLE_BRUKER_SAMPLES,
    EXAMPLE_DATA_CSV,
    EXAMPLE_LIPOPROTEINS_XML,
    EXAMPLE_METABOLITES_XML,
    EXAMPLE_METADATA_CSV,
)

DATE = dt.date(2026, 1, 2)
LIPO_XML = Path(str(EXAMPLE_LIPOPROTEINS_XML))


@pytest.fixture(scope="module")
def example() -> pd.DataFrame:
    return pd.read_csv(EXAMPLE_DATA_CSV)


@pytest.fixture(scope="module")
def table(example: pd.DataFrame) -> pd.DataFrame:
    """First three example samples without metabolites (no MetSCORE inputs)."""
    return example.loc[:, list(table_template(metscore=False).columns)].head(3)


@pytest.fixture(scope="module")
def table_with_metabolites(example: pd.DataFrame) -> pd.DataFrame:
    """First example sample with every input, MetSCORE included."""
    return example.iloc[[0]]


@pytest.fixture
def table_csv(table: pd.DataFrame, tmp_path: Path) -> Path:
    path = tmp_path / "table.csv"
    table.to_csv(path, index=False)
    return path


def _pdf_text(path: Path) -> str:
    reader = PdfReader(path)
    assert len(reader.pages) == 1
    return reader.pages[0].extract_text()


def _figure_text(figure) -> str:
    return "\n".join(t.get_text() for t in figure.findobj(Text))


# ---- Layout ---------------------------------------------------------------------


def test_heatmap_layout_matches_legacy() -> None:
    layout = heatmap_layout()
    assert layout.rows[:3] == ("Total", "HDL", "HDL-1")
    assert layout.rows[-2:] == ("VLDL-4", "VLDL-5")
    assert len(layout.rows) == 20
    assert len(layout.cells) == 110  # 112 Bruker variables minus ABA1 and LDHD
    assert layout.cells[("LDL-1", "Particle Number")] == "L1PN"
    assert layout.cells[("Total", "Triglycerides")] == "TPTG"


def test_text_colour_contrasts_with_cell() -> None:
    assert _text_colour(0.0) == "black"
    assert _text_colour(1.0) == "white"
    assert _text_colour(float("nan")) == "black"


def test_metscore_bands() -> None:
    assert metscore_band(0.1)[0] == "Optimal"
    assert metscore_band(0.25)[0] == "Moderate"
    assert metscore_band(0.74)[0] == "High"
    assert metscore_band(0.75)[0] == "Very High"
    assert metscore_band(1.0)[0] == "Very High"


# ---- Preparing samples --------------------------------------------------------


def test_missing_variables_are_listed(table: pd.DataFrame) -> None:
    # Only input columns: LDL5_LDL2 is computed from L5PN and L2PN.
    with pytest.raises(ValueError, match=r"1 input variable\(s\) missing: L2PN\.$"):
        prepare_report_samples(table.drop(columns="L2PN"), metscore=False)


def test_metscore_inputs_required_by_default(table: pd.DataFrame) -> None:
    with pytest.raises(MetscoreInputError, match=r"MetSCORE needs .*Glucose") as caught:
        prepare_report_samples(table, id_column="sample_id")
    assert "--no-metscore" not in str(caught.value)  # the hint is the interface's


def test_metscore_from_table(table_with_metabolites: pd.DataFrame) -> None:
    (sample,) = prepare_report_samples(table_with_metabolites, id_column="sample_id")
    assert sample.metscore is not None
    assert 0 <= sample.metscore <= 1


def test_incomplete_metscore_inputs_raise(table_with_metabolites: pd.DataFrame) -> None:
    data = table_with_metabolites.assign(Glucose=float("nan"))
    with pytest.raises(MetscoreInputError, match=r"could not be computed .*sample_001"):
        prepare_report_samples(data, id_column="sample_id")


def test_without_metscore(table: pd.DataFrame) -> None:
    data = table.assign(age=[30, 26.8, 50])
    samples = prepare_report_samples(data, id_column="sample_id", metscore=False)
    assert [s.sample_id for s in samples] == ["sample_001", "sample_002", "sample_003"]
    assert all(s.metscore is None for s in samples)
    assert len(samples[0].qps) == 113
    assert samples[1].age == 26.8 and samples[1].age_used == 26


def test_repeated_ids_raise(table: pd.DataFrame) -> None:
    data = table.assign(sample_id="same")
    with pytest.raises(ValueError, match="Repeated sample ids: same"):
        prepare_report_samples(data, id_column="sample_id", metscore=False)


# ---- Page content ----------------------------------------------------------------


def test_page_content(table: pd.DataFrame) -> None:
    (sample,) = prepare_report_samples(
        table.iloc[[0]], id_column="sample_id", metscore=pd.Series([0.42])
    )
    text = _figure_text(report_figure(sample, report_date=DATE))
    for expected in (
        "Metabolic Health Report",
        "Sample ID:",
        "sample_001",
        "Report date:",
        "2026-01-02",
        "Calculated parameters",
        "MetSCORE",
        "0.42",
        "Moderate",
        "Very High",
        "Notes (informative only",
        "Literature cut-offs:",
        "Not a clinical diagnosis",
        "10.1186/s12933-024-02363-3",
        "general_population_20_90_20250717",
    ):
        assert expected in text, expected
    assert text.count("not a cardiovascular risk estimate") == 1
    assert "ASSUMED" not in text
    assert "not computed" not in text


def test_assumed_and_clamped_values_are_visible(table: pd.DataFrame) -> None:
    data = table.iloc[[2]].drop(columns=["age", "sex"])
    (sample,) = prepare_report_samples(
        data, id_column="sample_id", metscore=False, assume_age=95, assume_sex="male"
    )
    text = _figure_text(report_figure(sample, report_date=DATE))
    assert "ASSUMED VALUES, not measured: age 95 and sex male" in text
    assert "outside the reference range 20-90" in text
    assert "male (assumed)" in text
    assert "MetSCORE\nnot computed" in text


# ---- Files ---------------------------------------------------------------------------


def test_write_report_files(table: pd.DataFrame, tmp_path: Path) -> None:
    (sample,) = prepare_report_samples(
        table.iloc[[0]], id_column="sample_id", metscore=False, model=None
    )
    files = write_report(sample, tmp_path, report_date=DATE)
    assert files.pdf.name == "sample_001_report.pdf"
    text = _pdf_text(files.pdf)
    assert "Metabolic Health Report" in text
    assert "Sample ID: sample_001" in text
    assert "not computed" in text
    height, width = mpimg.imread(files.profile_png).shape[:2]
    assert (width, height) == (3600, 1500)  # 12 x 5 inches at 300 dpi
    assert files.profile_svg.read_text(encoding="utf-8").startswith("<?xml")

    with pytest.raises(FileExistsError):
        write_report(sample, tmp_path, report_date=DATE)


def test_make_reports_checks_names_before_writing(
    table: pd.DataFrame, tmp_path: Path
) -> None:
    data = table.iloc[[0, 1]].assign(sample_id=["a/b", "a_b"])
    with pytest.raises(ValueError, match="same file"):
        make_reports(data, tmp_path, id_column="sample_id", metscore=False)
    assert not any(tmp_path.iterdir())


# ---- CLI -----------------------------------------------------------------------------


def _run(capsys, *argv: str) -> tuple[int, str, str]:
    try:
        status = main(list(argv))
    except SystemExit as exc:
        status = int(exc.code or 0)
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def test_cli_report_table(capsys, table_csv: Path, tmp_path: Path) -> None:
    output = tmp_path / "reports"
    status, out, err = _run(
        capsys, "report", str(table_csv), "--id-column", "sample_id",
        "--no-metscore", "-o", str(output), "--report-date", "2026-01-02",
    )  # fmt: skip
    assert status == 0, err
    assert len(out.split()) == 3
    assert "Report date: 2026-01-02" in _pdf_text(output / "sample_002_report.pdf")


def test_cli_report_example_table_with_metscore(capsys, tmp_path: Path) -> None:
    status, out, err = _run(
        capsys, "report", str(EXAMPLE_DATA_CSV), "--id-column", "sample_id",
        "-o", str(tmp_path),
    )  # fmt: skip
    assert status == 0, err
    assert len(out.split()) == len(pd.read_csv(EXAMPLE_DATA_CSV))
    assert "not computed" not in _pdf_text(tmp_path / "sample_001_report.pdf")


def test_cli_report_table_requires_metscore_inputs(
    capsys, table_csv: Path, tmp_path: Path
) -> None:
    output = tmp_path / "reports"
    status, _, err = _run(capsys, "report", str(table_csv), "-o", str(output))
    assert status == 2
    assert "MetSCORE needs variables missing" in err and METSCORE_HINT in err
    assert not output.exists()


def test_cli_report_names_only_missing_input_variables(
    capsys, table: pd.DataFrame, tmp_path: Path
) -> None:
    source = tmp_path / "in.csv"
    table.drop(columns="L2PN").to_csv(source, index=False)
    status, _, err = _run(
        capsys, "report", str(source), "--id-column", "sample_id",
        "--no-metscore", "-o", str(tmp_path / "reports"),
    )  # fmt: skip
    assert status == 2
    assert "1 input variable(s) missing: L2PN." in err
    assert "LDL5_LDL2" not in err  # computed, not an input


def test_cli_report_bruker_pair(capsys, tmp_path: Path) -> None:
    status, out, err = _run(
        capsys, "report", str(EXAMPLE_METABOLITES_XML), str(LIPO_XML),
        "--age", "40", "--sex", "male", "-o", str(tmp_path),
    )  # fmt: skip
    assert status == 0, err
    text = _pdf_text(Path(out.strip()))
    assert "MetSCORE" in text and "not computed" not in text


def test_cli_report_bruker_example_in_one_command(capsys, tmp_path: Path) -> None:
    examples = tmp_path / "ex"
    assert main(["examples", str(examples)]) == 0
    capsys.readouterr()
    reports = sorted(str(p) for p in (examples / "bruker").glob("*.xml"))
    status, out, err = _run(
        capsys, "report", *reports, "--metadata",
        str(examples / "bruker" / EXAMPLE_METADATA_CSV), "-o", str(tmp_path / "r"),
    )  # fmt: skip
    assert status == 0, err
    assert not err  # no warnings: every report has its age and sex
    assert len(out.split()) == len(EXAMPLE_BRUKER_SAMPLES)


def test_notes_cite_numbered_references() -> None:
    from lipocharts.report.figures import (
        CALCULATED_CAPTION,
        METSCORE_CAPTION,
        NOTES,
        REFERENCES,
    )

    marks = "¹²³⁴"
    assert [ref[0] for ref in REFERENCES] == list(marks)
    assert all("https://doi.org/" in ref for ref in REFERENCES)
    cited = " ".join((CALCULATED_CAPTION, METSCORE_CAPTION, *NOTES))
    assert all(mark in cited for mark in marks)
    (threshold,) = [n for n in NOTES if "HD/LD-LDL" in n]
    assert "descriptive threshold, not a clinical cut-off" in threshold


def test_cli_report_bruker_without_metabolites(capsys, tmp_path: Path) -> None:
    status, _, err = _run(
        capsys, "report", str(LIPO_XML), "--age", "40", "--sex", "male",
        "-o", str(tmp_path),
    )  # fmt: skip
    assert status == 2
    assert "missing for: sample_001" in err and METSCORE_HINT in err
    status, _, err = _run(
        capsys, "report", str(LIPO_XML), "--assume-age", "26", "--assume-sex", "male",
        "--no-metscore", "-o", str(tmp_path),
    )  # fmt: skip
    assert status == 0, err
    assert "ASSUMED VALUES" in _pdf_text(tmp_path / "sample_001_report.pdf")


def test_cli_report_strict_writes_nothing(
    capsys, table: pd.DataFrame, tmp_path: Path
) -> None:
    path = tmp_path / "in.csv"
    table.assign(LDCH=[1.0, None, 3.0]).to_csv(path, index=False)
    output = tmp_path / "reports"
    status, _, err = _run(
        capsys, "report", str(path), "--no-metscore", "--strict", "-o", str(output)
    )
    assert status == 2
    assert "no output written" in err
    assert not output.exists()


def test_logos_are_on_by_default(table: pd.DataFrame) -> None:
    (sample,) = prepare_report_samples(table.iloc[[0]], metscore=False)
    with_logos = report_figure(sample, report_date=DATE)
    without = report_figure(sample, report_date=DATE, logos=False)
    assert len(with_logos.axes) == len(without.axes) + 2
    assert sum(bool(ax.images) for ax in with_logos.axes) == 2


def test_cli_no_logo(capsys, table_csv: Path, tmp_path: Path) -> None:
    status, _, err = _run(
        capsys, "report", str(table_csv), "--id-column", "sample_id",
        "--no-metscore", "--no-logo", "-o", str(tmp_path / "reports"),
    )  # fmt: skip
    assert status == 0, err


def test_logos_embedded_at_native_resolution(
    table: pd.DataFrame, tmp_path: Path
) -> None:
    (sample,) = prepare_report_samples(table.iloc[[0]], metscore=False)
    files = write_report(sample, tmp_path, report_date=DATE)
    sizes = [image.image.size for image in PdfReader(files.pdf).pages[0].images]
    assert (3334, 1152) in sizes  # CIC bioGUNE logo, not resampled
    assert any(width > 1000 for width, _ in sizes if (width, _) != (3334, 1152))


def test_no_banner_space_without_warnings(table: pd.DataFrame) -> None:
    def heatmap_top(sample) -> float:
        figure = report_figure(sample, report_date=DATE)
        heatmap = max(figure.axes, key=lambda ax: ax.get_position().height)
        return heatmap.get_position().y1

    (plain,) = prepare_report_samples(table.iloc[[0]], metscore=False)
    (assumed,) = prepare_report_samples(
        table.iloc[[0]].drop(columns="age"), metscore=False, assume_age=40
    )
    assert heatmap_top(plain) > heatmap_top(assumed) + 0.02


# ---- In memory (GUI) -----------------------------------------------------------------


def test_prepare_reports_table_matches_score(
    table_with_metabolites: pd.DataFrame,
) -> None:
    from lipocharts import score

    batch = prepare_reports(table_with_metabolites, id_column="sample_id")
    expected = score(
        table_with_metabolites, id_column="sample_id", include_model_id=True
    )
    pd.testing.assert_frame_equal(
        batch.table.drop(columns="MetSCORE"), expected, check_like=False
    )
    assert batch.table["MetSCORE"].iloc[0] == batch.samples[0].metscore
    assert batch.samples == prepare_report_samples(
        table_with_metabolites, id_column="sample_id"
    )


def test_no_metscore_column_without_metscore(table: pd.DataFrame) -> None:
    batch = prepare_reports(table, id_column="sample_id", metscore=False)
    assert "MetSCORE" not in batch.table.columns


def test_render_report_matches_written_files(
    table: pd.DataFrame, tmp_path: Path
) -> None:
    (sample,) = prepare_report_samples(table.iloc[[0]], metscore=False)
    rendered = render_report(sample, report_date=DATE)
    files = write_report(sample, tmp_path, report_date=DATE)
    assert rendered.pdf == files.pdf.read_bytes()
    assert rendered.profile_png == files.profile_png.read_bytes()
    assert rendered.profile_svg == files.profile_svg.read_bytes()


def test_reports_zip(table: pd.DataFrame) -> None:
    import io
    import zipfile

    batch = prepare_reports(table, id_column="sample_id", metscore=False)
    calls: list[tuple[int, int]] = []
    archive = reports_zip(
        batch,
        report_date=DATE,
        progress=lambda done, total: calls.append((done, total)),
    )
    assert calls == [(1, 3), (2, 3), (3, 3)]
    assert archive == reports_zip(batch, report_date=DATE)  # deterministic
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        names = opened.namelist()
        results = pd.read_csv(opened.open("lipocharts_results.csv"))
    assert len(names) == 3 * 3 + 1
    assert "sample_002_report.pdf" in names
    assert "sample_003_qps_profile.png" in names
    assert list(results["sample_id"]) == list(table["sample_id"])


def test_reports_zip_checks_names(table: pd.DataFrame) -> None:
    data = table.iloc[[0, 1]].assign(sample_id=["a/b", "a_b"])
    batch = prepare_reports(data, id_column="sample_id", metscore=False)
    with pytest.raises(ValueError, match="same file"):
        reports_zip(batch)


def test_screen_panels_and_sample_table(table_with_metabolites: pd.DataFrame) -> None:
    from lipocharts.report import (
        calculated_figure,
        heatmap_figure,
        metscore_figure,
        sample_profile_figure,
        sample_table,
    )

    (sample,) = prepare_report_samples(table_with_metabolites)
    for figure in (
        heatmap_figure(sample.values, sample.qps),
        calculated_figure(sample.values, sample.qps),
        metscore_figure(sample.metscore),
        metscore_figure(None),
        sample_profile_figure(sample),
    ):
        figure.savefig(io.BytesIO(), format="png")
    rows = sample_table(sample)
    assert list(rows.columns) == ["code", "label", "group", "unit", "value", "qps"]
    assert len(rows) == 113
    assert rows["qps"].between(0, 1).all()
