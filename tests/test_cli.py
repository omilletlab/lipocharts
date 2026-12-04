"""Tests for the command-line interface."""

from pathlib import Path

import numpy as np
import pandas as pd

from lipocharts import __version__, score
from lipocharts.cli import main
from lipocharts.resources import (
    EXAMPLE_BRUKER_FILES,
    EXAMPLE_DATA_CSV,
    EXAMPLE_LIPOPROTEINS_XML,
    EXAMPLE_METADATA_CSV,
    example_metadata,
)

LIPO_XML = Path(str(EXAMPLE_LIPOPROTEINS_XML))
TABLE = Path(str(EXAMPLE_DATA_CSV))


def _run(capsys, *argv: str) -> tuple[int, str, str]:
    try:
        status = main(list(argv))
    except SystemExit as exc:
        status = int(exc.code or 0)
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def _second_report(tmp_path: Path, name: str = "sample_002") -> Path:
    path = tmp_path / f"{name}.xml"
    path.write_text(
        LIPO_XML.read_text(encoding="utf-8").replace("sample_001", name),
        encoding="utf-8",
    )
    return path


# ---- General ---------------------------------------------------------------


def test_version(capsys) -> None:
    status, out, _ = _run(capsys, "--version")
    assert status == 0
    assert __version__ in out


def test_command_is_required(capsys) -> None:
    status, _, err = _run(capsys)
    assert status == 2
    assert "COMMAND" in err


def test_models(capsys) -> None:
    status, out, _ = _run(capsys, "models")
    assert status == 0
    assert "general_population_20_90_20250717 (default)" in out
    assert "ages 20-90, 113 variables" in out


def test_examples(capsys, tmp_path: Path) -> None:
    destination = tmp_path / "ex"
    status, out, _ = _run(capsys, "examples", str(destination))
    assert status == 0
    assert out.strip() == str(destination)
    assert (destination / "example_data.csv").read_bytes() == TABLE.read_bytes()
    exported = sorted(p.name for p in (destination / "bruker").iterdir())
    assert exported == sorted(
        [*(f.name for f in EXAMPLE_BRUKER_FILES), EXAMPLE_METADATA_CSV]
    )
    metadata = pd.read_csv(destination / "bruker" / EXAMPLE_METADATA_CSV)
    pd.testing.assert_frame_equal(metadata, example_metadata())

    status, _, err = _run(capsys, "examples", str(destination))
    assert status == 2
    assert "already exist" in err
    assert _run(capsys, "examples", str(destination), "--overwrite")[0] == 0


# ---- score: table ----------------------------------------------------------


def test_score_table(capsys, tmp_path: Path) -> None:
    output = tmp_path / "out.csv"
    status, out, err = _run(
        capsys, "score", str(TABLE), "--id-column", "sample_id", "-o", str(output)
    )
    assert status == 0, err
    assert out.strip() == str(output)

    result = pd.read_csv(output)
    expected = score(pd.read_csv(TABLE), id_column="sample_id")
    assert list(result.columns[:10]) == [
        "sample_id", "sex", "sex_assumed", "age", "age_used", "age_truncated",
        "age_clamped", "age_assumed", "model_id", "ABA1",
    ]  # fmt: skip
    assert (result["model_id"] == "general_population_20_90_20250717").all()
    codes = list(expected.columns[8:])
    assert len(codes) == 113
    # CSV keeps full precision: values read back are identical.
    np.testing.assert_array_equal(result[codes].to_numpy(), expected[codes].to_numpy())


def test_score_xlsx_round_trip(capsys, tmp_path: Path) -> None:
    table = tmp_path / "in.xlsx"
    pd.read_csv(TABLE).to_excel(table, index=False)
    output = tmp_path / "out.xlsx"
    status, _, err = _run(capsys, "score", str(table), "-o", str(output))
    assert status == 0, err
    assert len(pd.read_excel(output)) == len(pd.read_csv(TABLE))


def test_existing_output_is_not_overwritten(capsys, tmp_path: Path) -> None:
    output = tmp_path / "out.csv"
    output.write_text("keep", encoding="utf-8")
    status, _, err = _run(capsys, "score", str(TABLE), "-o", str(output))
    assert status == 2
    assert "Use --overwrite" in err
    assert output.read_text(encoding="utf-8") == "keep"
    assert _run(capsys, "score", str(TABLE), "-o", str(output), "--overwrite")[0] == 0


def test_bruker_options_rejected_for_tables(capsys, tmp_path: Path) -> None:
    status, _, err = _run(
        capsys, "score", str(TABLE), "--age", "30", "-o", str(tmp_path / "o.csv")
    )
    assert status == 2
    assert "--age applies only to Bruker XML input" in err


def test_table_errors_are_reported(capsys, tmp_path: Path) -> None:
    table = tmp_path / "in.csv"
    data = pd.read_csv(TABLE)
    data.loc[data["sample_id"] == "sample_002", "sex"] = "X"
    data.to_csv(table, index=False)
    status, _, err = _run(
        capsys,
        "score",
        str(table),
        "--id-column",
        "sample_id",
        "-o",
        str(tmp_path / "o.csv"),
    )
    assert status == 2
    assert "sample_002: 'X'" in err


def test_unsupported_inputs(capsys, tmp_path: Path) -> None:
    status, _, err = _run(capsys, "score", str(TABLE), str(LIPO_XML))
    assert status == 2
    assert "Expected one .csv/.xlsx table" in err


# ---- score: Bruker ---------------------------------------------------------


def test_score_bruker_with_age_and_sex(capsys, tmp_path: Path) -> None:
    output = tmp_path / "out.csv"
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), "--age", "40", "--sex", "M", "-o", str(output)
    )
    assert status == 0, err
    result = pd.read_csv(output)
    assert result.loc[0, "sample_id"] == "sample_001"
    assert result.loc[0, "sex"] == "male"
    assert not result.loc[0, "age_assumed"]
    # Same QPS as the example table row of this sample, with the same age and sex.
    row = pd.read_csv(TABLE).query("sample_id == 'sample_001'")
    expected = score(row.assign(age=40, sex="male"), id_column="sample_id")
    assert result.loc[0, "LDCH"] == expected.loc[0, "LDCH"]


def test_score_bruker_assumed_values_are_flagged(capsys, tmp_path: Path) -> None:
    output = tmp_path / "out.csv"
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), "--assume-age", "26", "--assume-sex", "male",
        "-o", str(output),
    )  # fmt: skip
    assert status == 0, err
    result = pd.read_csv(output)
    assert result.loc[0, "age_assumed"] and result.loc[0, "sex_assumed"]


def test_score_bruker_requires_age(capsys, tmp_path: Path) -> None:
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), "--sex", "M", "-o", str(tmp_path / "o.csv")
    )
    assert status == 2
    assert "do not contain age" in err


def test_age_option_needs_single_file(capsys, tmp_path: Path) -> None:
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), str(_second_report(tmp_path)),
        "--age", "40", "--sex", "M", "-o", str(tmp_path / "o.csv"),
    )  # fmt: skip
    assert status == 2
    assert "--metadata" in err


def test_score_bruker_with_metadata(capsys, tmp_path: Path) -> None:
    metadata = tmp_path / "meta.csv"
    pd.DataFrame(
        {"sample_id": ["sample_001", "sample_002", "sample_999"], "age": [40, 26.8, 50],
         "sex": ["male", "F", "M"]}
    ).to_csv(metadata, index=False)  # fmt: skip
    output = tmp_path / "out.csv"
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), str(_second_report(tmp_path)),
        "--metadata", str(metadata), "-o", str(output),
    )  # fmt: skip
    assert status == 0, err
    assert "warning: Metadata rows without a Bruker report ignored: sample_999" in err
    result = pd.read_csv(output)
    assert list(result["sample_id"]) == ["sample_001", "sample_002"]
    assert list(result["age_used"]) == [40, 26]
    assert list(result["sex"]) == ["male", "female"]


def test_metadata_missing_sample_is_an_error(capsys, tmp_path: Path) -> None:
    metadata = tmp_path / "meta.csv"
    pd.DataFrame({"sample_id": ["sample_001"], "age": [40], "sex": ["male"]}).to_csv(
        metadata, index=False
    )
    status, _, err = _run(
        capsys, "score", str(LIPO_XML), str(_second_report(tmp_path)),
        "--metadata", str(metadata), "-o", str(tmp_path / "o.csv"),
    )  # fmt: skip
    assert status == 2
    assert "No metadata" in err and "sample_002" in err


# ---- Warnings --------------------------------------------------------------


def _table_with_missing_value(tmp_path: Path) -> Path:
    table = tmp_path / "in.csv"
    data = pd.read_csv(TABLE)
    data.loc[1, "LDCH"] = np.nan
    data.to_csv(table, index=False)
    return table


def test_warnings_go_to_stderr(capsys, tmp_path: Path) -> None:
    output = tmp_path / "o.csv"
    status, _, err = _run(
        capsys, "score", str(_table_with_missing_value(tmp_path)),
        "--id-column", "sample_id", "-o", str(output),
    )  # fmt: skip
    assert status == 0
    assert "lipocharts: warning: Missing input values give NA QPS for LDCH" in err
    assert output.exists()


def test_strict_turns_warnings_into_errors(capsys, tmp_path: Path) -> None:
    output = tmp_path / "o.csv"
    status, _, err = _run(
        capsys, "score", str(_table_with_missing_value(tmp_path)), "--strict",
        "-o", str(output),
    )  # fmt: skip
    assert status == 2
    assert "--strict; no output written" in err
    assert not output.exists()
