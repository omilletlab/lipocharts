"""Tests for assembling inputs: Bruker report pairs and metadata."""

import tempfile
from pathlib import Path

import pandas as pd
import pytest

from lipocharts import LipochartsWarning, MetscoreInputError
from lipocharts.inputs import (
    NO_LIPOPROTEINS,
    NO_METABOLITES,
    PAIRED,
    merge_metadata,
    read_bruker_files,
    read_bruker_uploads,
    table_template,
)
from lipocharts.metscore_adapter import missing_metscore_variables
from lipocharts.resources import EXAMPLE_LIPOPROTEINS_XML, EXAMPLE_METABOLITES_XML
from lipocharts.tabular import missing_variables
from lipocharts.variables import bruker_variables

LIPO_XML = Path(str(EXAMPLE_LIPOPROTEINS_XML))
META_XML = Path(str(EXAMPLE_METABOLITES_XML))


def _renamed(source: Path, tmp_path: Path, sample: str) -> Path:
    """Copy of a report with another sample name."""
    path = tmp_path / f"{sample}_{source.name}"
    path.write_text(
        source.read_text(encoding="utf-8").replace("sample_001", sample),
        encoding="utf-8",
    )
    return path


# ---- read_bruker_files -----------------------------------------------------


def test_pair_in_any_order() -> None:
    result = read_bruker_files([META_XML, LIPO_XML])
    assert list(result.data["sample_id"]) == ["sample_001"]
    assert len(result.data.columns) == 1 + 112
    row = result.files.iloc[0]
    assert row["status"] == PAIRED
    assert row["lipoprotein_report"] == LIPO_XML.name
    assert row["metabolite_report"] == META_XML.name
    metscore = result.metscore_for_report()
    assert 0 <= metscore.iloc[0] <= 1


def test_lipoproteins_without_metabolites(tmp_path: Path) -> None:
    second = _renamed(LIPO_XML, tmp_path, "sample_002")
    result = read_bruker_files([LIPO_XML, META_XML, second])
    statuses = dict(zip(result.files["sample_id"], result.files["status"], strict=True))
    assert statuses == {"sample_001": PAIRED, "sample_002": NO_METABOLITES}
    assert result.metscore.isna().tolist() == [False, True]
    with pytest.raises(MetscoreInputError, match="missing for: sample_002"):
        result.metscore_for_report()


def test_metabolites_without_lipoproteins(tmp_path: Path) -> None:
    orphan = _renamed(META_XML, tmp_path, "sample_002")
    with pytest.raises(ValueError, match=r"without a lipoprotein report.*sample_002"):
        read_bruker_files([LIPO_XML, META_XML, orphan])


def test_without_metscore_metabolites_are_ignored(tmp_path: Path) -> None:
    orphan = _renamed(META_XML, tmp_path, "sample_002")
    with pytest.warns(LipochartsWarning, match="Metabolite reports ignored"):
        result = read_bruker_files([LIPO_XML, META_XML, orphan], metscore=False)
    assert result.metscore is None
    assert result.metscore_for_report() is False
    assert NO_LIPOPROTEINS in set(result.files["status"])


def test_no_lipoprotein_report() -> None:
    with pytest.raises(ValueError, match="No Bruker lipoprotein report"):
        read_bruker_files([META_XML])


# ---- read_bruker_uploads ---------------------------------------------------


def _temporary_dirs() -> set[Path]:
    return set(Path(tempfile.gettempdir()).glob("lipocharts-*"))


def test_uploads_match_files() -> None:
    before = _temporary_dirs()
    uploads = [(p.name, p.read_bytes()) for p in (META_XML, LIPO_XML)]
    result = read_bruker_uploads(uploads)
    expected = read_bruker_files([META_XML, LIPO_XML])
    pd.testing.assert_frame_equal(result.data, expected.data)
    pd.testing.assert_frame_equal(result.files, expected.files)
    pd.testing.assert_series_equal(result.metscore, expected.metscore)
    assert _temporary_dirs() == before


def test_upload_errors_use_original_names() -> None:
    before = _temporary_dirs()
    uploads = [("../my lipo.xml", LIPO_XML.read_bytes()), ("broken.xml", b"<RESULTS")]
    with pytest.raises(ValueError) as caught:
        read_bruker_uploads(uploads)
    message = str(caught.value)
    assert "broken.xml" in message
    assert tempfile.gettempdir() not in message
    assert caught.value.__cause__ is None
    assert _temporary_dirs() == before


# ---- merge_metadata --------------------------------------------------------


@pytest.fixture
def data() -> pd.DataFrame:
    return pd.DataFrame({"sample_id": ["a", "b"], "LDCH": [1.0, 2.0]})


def test_merge_metadata(data: pd.DataFrame) -> None:
    metadata = pd.DataFrame(
        {"sample_id": ["b", "a"], "age": [30, 40], "sex": ["F", "M"], "x": [0, 0]}
    )
    merged = merge_metadata(data, metadata)
    assert list(merged.columns) == ["sample_id", "LDCH", "age", "sex"]
    assert list(merged["age"]) == [40, 30]


def test_merge_metadata_errors(data: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match=r"Metadata file m\.csv has no 'sample_id'"):
        merge_metadata(data, pd.DataFrame({"id": ["a"]}), source="m.csv")
    repeated = pd.DataFrame({"sample_id": ["a", "a", "b"], "age": [1, 2, 3]})
    with pytest.raises(ValueError, match="repeats sample ids: a"):
        merge_metadata(data, repeated)
    with pytest.raises(ValueError, match=r"No metadata for sample.*: b"):
        merge_metadata(data, pd.DataFrame({"sample_id": ["a"], "age": [1]}))


def test_merge_metadata_warns_about_unused_rows(data: pd.DataFrame) -> None:
    metadata = pd.DataFrame({"sample_id": ["a", "b", "c"], "age": [1, 2, 3]})
    with pytest.warns(LipochartsWarning, match="ignored: c"):
        merge_metadata(data, metadata)


# ---- table_template --------------------------------------------------------


def test_table_template_has_every_input_column() -> None:
    template = table_template()
    assert template.empty
    assert list(template.columns[:3]) == ["sample_id", "age", "sex"]
    assert template.columns.is_unique
    assert missing_variables(template) == []
    assert missing_metscore_variables(template) == []


def test_table_template_without_metscore() -> None:
    template = table_template(metscore=False)
    codes = [v.code for v in bruker_variables()]
    assert list(template.columns) == ["sample_id", "age", "sex", *codes]
