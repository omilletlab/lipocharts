"""Tests for reading Bruker lipoprotein reports."""

import re
from pathlib import Path

import pandas as pd
import pytest

from lipocharts.bruker import read_lipoprotein_report, read_lipoprotein_reports
from lipocharts.resources import (
    EXAMPLE_DATA_CSV,
    EXAMPLE_LIPOPROTEINS_XML,
    EXAMPLE_METABOLITES_XML,
)

# Every LDCH parameter of a report (Bruker lists it twice, with the same value).
LDCH = re.compile(r'<PARAMETER[^>]*name="LDCH"[^>]*>.*?</PARAMETER>', re.DOTALL)


def test_read_example_report() -> None:
    report = read_lipoprotein_report(EXAMPLE_LIPOPROTEINS_XML)
    assert report.sample_id == "sample_001"
    assert len(report.values) == 112
    values = report.values  # noqa: PD011 (a mapping, not a pandas object)
    table = pd.read_csv(EXAMPLE_DATA_CSV).set_index("sample_id")
    assert values["LDCH"] == table.loc["sample_001", "LDCH"]
    # ABA1 is unitless, reported as "-/-".
    assert values["ABA1"] == table.loc["sample_001", "ABA1"]


def test_read_several_reports(tmp_path: Path) -> None:
    second = tmp_path / "second.xml"
    second.write_text(
        EXAMPLE_LIPOPROTEINS_XML.read_text(encoding="utf-8").replace(
            'name="sample_001"', 'name="sample_002"'
        ),
        encoding="utf-8",
    )
    table = read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML, second])
    assert list(table["sample_id"]) == ["sample_001", "sample_002"]
    assert table.shape == (2, 113)


def test_duplicate_sample_ids_raise() -> None:
    with pytest.raises(ValueError, match="appears in"):
        read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML, EXAMPLE_LIPOPROTEINS_XML])


def test_no_reports_raise() -> None:
    with pytest.raises(ValueError, match="No Bruker"):
        read_lipoprotein_reports([])


def test_metabolite_report_is_rejected() -> None:
    with pytest.raises(ValueError, match="not a Bruker lipoprotein"):
        read_lipoprotein_report(EXAMPLE_METABOLITES_XML)


def test_missing_variable_is_rejected(tmp_path: Path) -> None:
    text = EXAMPLE_LIPOPROTEINS_XML.read_text(encoding="utf-8")
    broken = tmp_path / "broken.xml"
    broken.write_text(LDCH.sub("", text), encoding="utf-8")
    with pytest.raises(ValueError, match=r"lacks 1 lipoprotein variable.*LDCH"):
        read_lipoprotein_report(broken)


def test_unexpected_unit_is_rejected(tmp_path: Path) -> None:
    text = EXAMPLE_LIPOPROTEINS_XML.read_text(encoding="utf-8")
    patched = LDCH.sub(
        lambda m: m.group(0).replace('unit="mg/dL"', 'unit="mmol/L"'), text
    )
    broken = tmp_path / "units.xml"
    broken.write_text(patched, encoding="utf-8")
    with pytest.raises(ValueError, match=r"LDCH: 'mmol/L' \(expected 'mg/dL'\)"):
        read_lipoprotein_report(broken)


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_lipoprotein_report(tmp_path / "nope.xml")
