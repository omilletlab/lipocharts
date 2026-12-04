"""The packaged examples: de-identified, consistent and validated against R.

The example table and the Bruker report pairs come from the same reports
(``scripts/build_examples.py``), so the reports must give exactly the rows of
the table and the same results. MetSCORE is checked against the values
computed by the legacy R model (``tests/data/metscore_check.csv``).
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from metscore.bruker import read_bruker_report
from metscore.bruker_input import prepare_bruker_input

from lipocharts.inputs import SAMPLE_ID, read_bruker_files, table_template
from lipocharts.metscore_adapter import metscore_from_table
from lipocharts.report import prepare_reports
from lipocharts.resources import (
    EXAMPLE_BRUKER_DIR,
    EXAMPLE_BRUKER_FILES,
    EXAMPLE_BRUKER_SAMPLES,
    EXAMPLE_DATA_CSV,
)

METSCORE_R = Path(__file__).parent / "data" / "metscore_check.csv"
#: Values written by scripts/anonymize_bruker_examples.py.
PLACEHOLDER_DATE = "01-Jan-2000 00:00:00"
PROJECT_LABEL = "lipocharts example (de-identified)"


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    return pd.read_csv(EXAMPLE_DATA_CSV)


@pytest.fixture(scope="module")
def bruker_rows(table: pd.DataFrame) -> pd.DataFrame:
    """Rows of the table for the samples with packaged reports."""
    rows = table[table[SAMPLE_ID].isin(EXAMPLE_BRUKER_SAMPLES)]
    return rows.reset_index(drop=True)


def test_example_table_has_the_template_columns(table: pd.DataFrame) -> None:
    assert list(table.columns) == list(table_template().columns)
    assert list(table[SAMPLE_ID]) == [f"sample_{i:03d}" for i in range(1, 11)]
    assert not table.isna().any().any()
    assert set(table["sex"]) == {"female", "male"}
    assert (table["age"] == table["age"].round()).all()  # whole years


def test_bruker_reports_give_the_table_rows(bruker_rows: pd.DataFrame) -> None:
    files = [Path(str(f)) for f in EXAMPLE_BRUKER_FILES]
    lipoproteins = read_bruker_files(files).data
    pd.testing.assert_frame_equal(
        lipoproteins, bruker_rows[lipoproteins.columns], check_exact=True
    )
    metabolites = [
        c for c in bruker_rows.columns if c not in table_template(metscore=False)
    ]
    for sample_id, row in bruker_rows.set_index(SAMPLE_ID).iterrows():
        values = prepare_bruker_input(
            read_bruker_report(
                Path(str(EXAMPLE_BRUKER_DIR / f"{sample_id}_metabolites.xml"))
            ),
            read_bruker_report(
                Path(str(EXAMPLE_BRUKER_DIR / f"{sample_id}_lipoproteins.xml"))
            ),
        ).iloc[0]
        assert (values[metabolites] == row[metabolites]).all(), sample_id


def test_bruker_reports_and_table_give_the_same_results(
    bruker_rows: pd.DataFrame,
) -> None:
    bruker = read_bruker_files([Path(str(f)) for f in EXAMPLE_BRUKER_FILES])
    covariates = bruker_rows[[SAMPLE_ID, "age", "sex"]]
    from_bruker = prepare_reports(
        bruker.data.merge(covariates, on=SAMPLE_ID),
        id_column=SAMPLE_ID,
        metscore=bruker.metscore_for_report(),
    ).table
    from_table = prepare_reports(bruker_rows, id_column=SAMPLE_ID).table
    pd.testing.assert_frame_equal(
        from_bruker.drop(columns="MetSCORE"),
        from_table.drop(columns="MetSCORE"),
        check_exact=True,
    )
    # MetSCORE of each report pair equals that of its table row exactly. A
    # table of several rows is predicted in one matrix product, whose rounding
    # differs from one row at a time by a few units in the last place.
    for i in range(len(bruker_rows)):
        single = prepare_reports(bruker_rows.iloc[[i]], id_column=SAMPLE_ID).table
        assert from_bruker["MetSCORE"].iloc[i] == single["MetSCORE"].iloc[0]
    np.testing.assert_allclose(
        from_bruker["MetSCORE"], from_table["MetSCORE"], rtol=0, atol=1e-12
    )


def test_metscore_matches_the_legacy_r_model(table: pd.DataFrame) -> None:
    expected = pd.read_csv(METSCORE_R).set_index(SAMPLE_ID)["MetSCORE_R"]
    computed = np.asarray(metscore_from_table(table), dtype=float)
    np.testing.assert_allclose(
        computed, expected.loc[table[SAMPLE_ID]].to_numpy(), rtol=0, atol=1e-8
    )


@pytest.mark.parametrize("path", EXAMPLE_BRUKER_FILES, ids=lambda f: f.name)
def test_bruker_examples_are_de_identified(path) -> None:
    root = ET.fromstring(path.read_bytes())
    sample = root.find("SAMPLE")
    assert sample.get("name") == path.name.rsplit("_", 1)[0]
    assert sample.get("date") == PLACEHOLDER_DATE
    assert sample.get("project") == PROJECT_LABEL
    assert root.get("version") in {"Version 1.0.0", "Quant-PS 2.0.0  Reseach Use Only"}
