"""Tests for the MetSCORE integration (computed by the metscore package)."""

import metscore
import numpy as np
import pandas as pd
import pytest
from metscore.resources import EXAMPLE_DATA_CSV

from lipocharts import LipochartsWarning
from lipocharts.metscore_adapter import (
    metscore_from_bruker,
    metscore_from_table,
    missing_metscore_variables,
)
from lipocharts.resources import EXAMPLE_LIPOPROTEINS_XML, EXAMPLE_METABOLITES_XML


@pytest.fixture(scope="module")
def example() -> pd.DataFrame:
    return pd.read_csv(EXAMPLE_DATA_CSV)


def test_table_matches_metscore(example: pd.DataFrame) -> None:
    expected = metscore.predict(example)["MetSCORE"].to_numpy()
    result = metscore_from_table(example)
    np.testing.assert_array_equal(result.to_numpy(), expected)
    assert result.name == "MetSCORE"


def test_lipoprotein_codes_ignore_case(example: pd.DataFrame) -> None:
    lowered = example.rename(columns=lambda c: c.lower() if c.isupper() else c)
    np.testing.assert_array_equal(
        metscore_from_table(lowered).to_numpy(),
        metscore_from_table(example).to_numpy(),
    )


def test_missing_value_gives_na_and_warning(example: pd.DataFrame) -> None:
    data = example.copy()
    data.loc[2, "Glucose"] = np.nan
    with pytest.warns(LipochartsWarning, match="NA for 1 sample.*sample_003"):
        result = metscore_from_table(data, ids=data["sample_id"])
    assert np.isnan(result.iloc[2])
    assert result.drop(index=2).notna().all()


def test_missing_variables_raise(example: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="missing from the data: Glucose"):
        metscore_from_table(example.drop(columns="Glucose"))


def test_missing_metscore_variables(example: pd.DataFrame) -> None:
    assert missing_metscore_variables(example) == []
    lowered = example.rename(columns=lambda c: c.lower() if c.isupper() else c)
    assert missing_metscore_variables(lowered) == []  # lipoproteins: any case
    renamed = example.rename(columns={"Glucose": "glucose"}).drop(columns="Alanine")
    assert missing_metscore_variables(renamed) == ["Alanine", "Glucose"]


def test_bruker_pair() -> None:
    value = metscore_from_bruker(EXAMPLE_METABOLITES_XML, EXAMPLE_LIPOPROTEINS_XML)
    expected = metscore.predict_bruker_files(
        EXAMPLE_METABOLITES_XML, EXAMPLE_LIPOPROTEINS_XML
    )["MetSCORE"].iloc[0]
    assert value == expected
    assert 0 <= value <= 1
