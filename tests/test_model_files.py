"""Integrity tests for the packaged reference tables exported from R.

These tests use only the standard library so they check the files themselves,
independently of the code that will later load them.
"""

import csv
import hashlib
import json
from importlib.resources import files

import pytest

MODEL_ID = "general_population_20_90_20250717"
DATA_DIR = files("lipocharts") / "data"
MODEL_DIR = DATA_DIR / "models" / MODEL_ID

AGES = list(range(20, 91))
SEXES = ["female", "male"]
N_VARIABLES = 113


@pytest.fixture(scope="module")
def manifest() -> dict:
    return json.loads((MODEL_DIR / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def rows() -> list[dict[str, str]]:
    with (MODEL_DIR / "quantiles.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture(scope="module")
def dictionary() -> list[dict[str, str]]:
    with (DATA_DIR / "variables.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_quantiles_checksum_matches_manifest(manifest: dict) -> None:
    content = (MODEL_DIR / "quantiles.csv").read_bytes()
    assert hashlib.sha256(content).hexdigest() == manifest["files"]["quantiles.csv"]


def test_manifest_metadata(manifest: dict) -> None:
    assert manifest["schema_version"] == 1
    assert manifest["model_id"] == MODEL_ID
    assert manifest["age_range"] == [AGES[0], AGES[-1]]
    assert manifest["sexes"] == SEXES
    assert manifest["n_variables"] == N_VARIABLES


def test_table_is_a_complete_grid(rows: list[dict[str, str]], manifest: dict) -> None:
    keys = [(row["variable"], row["sex"], int(row["age"])) for row in rows]
    variables = sorted({key[0] for key in keys})

    assert len(variables) == N_VARIABLES
    assert len(keys) == len(set(keys)) == manifest["n_rows"]
    assert set(keys) == {(v, s, a) for v in variables for s in SEXES for a in AGES}


def test_probabilities_and_values_strictly_increase(
    rows: list[dict[str, str]],
) -> None:
    for row in rows:
        probs = [float(row[f"p{k}"]) for k in range(1, 6)]
        values = [float(row[f"q{k}"]) for k in range(1, 6)]
        assert probs == sorted(set(probs)), row["variable"]
        assert values == sorted(set(values)), row["variable"]


def test_numbers_are_written_with_17_significant_digits(
    rows: list[dict[str, str]],
) -> None:
    # Guarantees an exact round trip with any correctly rounding parser.
    # R's own parser is not one, so shorter forms checked in R are unsafe.
    columns = [f"p{k}" for k in range(1, 6)] + [f"q{k}" for k in range(1, 6)]
    for row in rows:
        for column in columns:
            text = row[column]
            assert f"{float(text):.17g}" == text, (row["variable"], column, text)


def test_probabilities_match_manifest_sources(
    rows: list[dict[str, str]], manifest: dict
) -> None:
    expected = {
        variable: source["probs"]
        for source in manifest["sources"]
        for variable in source["variables"]
    }
    assert len(expected) == N_VARIABLES
    for row in rows:
        probs = [float(row[f"p{k}"]) for k in range(1, 6)]
        assert probs == expected[row["variable"]], row["variable"]


def test_ldl5_ldl2_uses_p10_p90(manifest: dict) -> None:
    (source,) = [s for s in manifest["sources"] if "LDL5_LDL2" in s["variables"]]
    assert source["probs"] == [0.1, 0.25, 0.5, 0.75, 0.9]
    assert source["provenance"].startswith("P10/P90 table")


def test_dictionary_phase1_matches_table(
    dictionary: list[dict[str, str]], rows: list[dict[str, str]]
) -> None:
    codes = [entry["code"] for entry in dictionary]
    assert len(codes) == len(set(codes)) == 128
    phase1 = {entry["code"] for entry in dictionary if entry["phase"] == "1"}
    assert phase1 == {row["variable"] for row in rows}


def test_dictionary_origins_and_units(dictionary: list[dict[str, str]]) -> None:
    by_origin: dict[str, set[str]] = {}
    for entry in dictionary:
        by_origin.setdefault(entry["origin"], set()).add(entry["code"])

    ratios = {f"{p}A1_{p}A2_ratio" for p in ("HD", "H1", "H2", "H3", "H4", "TP")}
    assert len(by_origin["bruker"]) == 112
    assert by_origin["derived_nmr"] == {"LDL5_LDL2", "AIP_NMR", *ratios}
    assert by_origin["lab"] == {"TC", "TG", "HDLC", "nonHDLC"}
    assert by_origin["derived_lab"] == {"LDLC", "remC", "AIP"}
    assert by_origin[""] == {"LDLHDL"}

    for entry in dictionary:
        code, unit = entry["code"], entry["unit"]
        if entry["origin"] == "bruker":
            if code.endswith("PN"):
                assert unit == "nmol/L", code
            elif code in {"ABA1", "LDHD"}:
                assert unit == "", code
            else:
                assert unit == "mg/dL", code
        elif code in by_origin["derived_nmr"] or code == "AIP":
            assert unit == "", code  # ratios are unitless
        elif code != "LDLHDL":
            assert unit == "mg/dL", code


def test_dictionary_formulas_and_phases(dictionary: list[dict[str, str]]) -> None:
    entries = {entry["code"]: entry for entry in dictionary}
    for entry in dictionary:
        derived = entry["origin"].startswith("derived")
        assert bool(entry["formula"]) == derived, entry["code"]
        assert (entry["formula_status"] == "confirmed") == derived, entry["code"]

    assert entries["LDL5_LDL2"]["formula"] == "L5PN / L2PN"
    assert entries["AIP"]["formula"] == "TG / HDLC"  # direct ratio, no log
    assert entries["AIP_NMR"]["formula"] == "TPTG / HDCH"
    assert entries["remC"]["formula"] == "TC - HDLC - LDLC"

    phase2 = {code for code, entry in entries.items() if entry["phase"] == "2"}
    assert len(phase2) == 14
    assert all(entries[c]["source"] == "Supplementary Table S12" for c in phase2)

    pending = entries["LDLHDL"]
    assert (pending["phase"], pending["formula_status"]) == ("", "pending")
