"""Tests for the tabular API (lipocharts.tabular.score)."""

import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lipocharts import (
    LipochartsWarning,
    load_model,
    missing_input_variables,
    missing_variables,
    read_lipoprotein_reports,
    score,
)
from lipocharts.resources import EXAMPLE_LIPOPROTEINS_XML
from lipocharts.tabular import COVARIATE_COLUMNS

GOLDEN_DIR = Path(__file__).parent / "fixtures" / "golden"


def _frame(**columns) -> pd.DataFrame:
    base = {"id": ["A", "B"], "age": [30, 45.5], "sex": ["male", "F"]}
    base.update(columns)
    return pd.DataFrame(base)


# ---- Golden: legacy compute_model_qps --------------------------------------


def test_synthetic_dataset_matches_legacy() -> None:
    data = pd.read_csv(GOLDEN_DIR / "synthetic_input.csv")
    golden = pd.read_csv(GOLDEN_DIR / "synthetic_qps.csv")
    golden["code"] = golden["column"].str.upper()
    # pivot (not pivot_table): duplicated entries must fail, not be averaged.
    expected = golden.pivot(index="cic_id", columns="code", values="qps")  # noqa: PD010

    with pytest.warns(LipochartsWarning) as record:
        result = score(data, id_column="cic_id")
    messages = " | ".join(str(w.message) for w in record)
    # LDL5_LDL2 is given and consistent with L5PN / L2PN: recomputed silently.
    assert "differs" not in messages
    assert "LDL5_LDL2 (L5PN / L2PN) is NA for 1 sample(s) (S03)" in messages
    assert "ABA1 (1: S02)" in messages
    assert "L2PN (1: S03)" in messages

    actual = result.set_index("cic_id")[expected.columns]
    np.testing.assert_array_equal(
        actual.to_numpy(float), expected.loc[actual.index].to_numpy(float)
    )


# ---- Output structure ------------------------------------------------------


def test_output_columns_index_and_attrs() -> None:
    data = _frame(LDCH=[100.0, 120.0], hdch=[50.0, 60.0])
    data.index = [10, 20]
    result = score(data, id_column="id")
    assert list(result.columns) == ["id", *COVARIATE_COLUMNS, "HDCH", "LDCH"]
    assert list(result.index) == [10, 20]
    assert result.attrs["model_id"] == load_model().model_id
    assert list(result["sex"]) == ["male", "female"]
    assert list(result["age_used"]) == [30, 45]
    assert list(result["age_truncated"]) == [False, True]
    assert not result["age_assumed"].any()
    assert not result["sex_assumed"].any()


def test_qps_equals_model_qps() -> None:
    data = _frame(LDCH=[100.0, 120.0])
    result = score(data, id_column="id")
    expected = load_model().qps("LDCH", [100.0, 120.0], [30, 45.5], ["male", "F"])
    np.testing.assert_array_equal(result["LDCH"], expected)


def test_unknown_columns_are_ignored() -> None:
    result = score(_frame(LDCH=[100.0, 120.0], Glucose=[5.0, 6.0], note=["x", "y"]))
    assert "Glucose" not in result.columns
    assert "note" not in result.columns


# ---- Age and sex -----------------------------------------------------------


def test_assumed_values_are_recorded() -> None:
    data = pd.DataFrame({"LDCH": [100.0, 120.0]})
    result = score(data, assume_age=26, assume_sex="male")
    assert result["age_assumed"].all()
    assert result["sex_assumed"].all()
    assert list(result["age"]) == [26.0, 26.0]
    assert list(result["sex"]) == ["male", "male"]


def test_clamped_age_is_flagged() -> None:
    result = score(_frame(age=[15, 95], LDCH=[100.0, 120.0]))
    assert list(result["age_used"]) == [20, 90]
    assert result["age_clamped"].all()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"assume_age": 26}, "assume_age cannot be used"),
        ({"assume_sex": "male"}, "assume_sex cannot be used"),
    ],
)
def test_assumed_values_require_absent_column(kwargs, message) -> None:
    with pytest.raises(ValueError, match=message):
        score(_frame(LDCH=[100.0, 120.0]), **kwargs)


@pytest.mark.parametrize("column", ["age", "sex"])
def test_missing_covariate_column_raises(column: str) -> None:
    data = _frame(LDCH=[100.0, 120.0]).drop(columns=column)
    with pytest.raises(ValueError, match=f"{column.capitalize()} column '{column}'"):
        score(data)


def test_unknown_sex_names_sample_and_value() -> None:
    data = _frame(sex=["male", "X"], LDCH=[100.0, 120.0])
    with pytest.raises(ValueError, match="B: 'X'"):
        score(data, id_column="id")


def test_missing_age_names_sample() -> None:
    data = _frame(age=[30, None], LDCH=[100.0, 120.0])
    with pytest.raises(ValueError, match=r"Missing or non-numeric age .*B: nan"):
        score(data, id_column="id")


# ---- Variable matching -----------------------------------------------------


def test_two_columns_for_one_variable_raise() -> None:
    data = _frame(LDCH=[100.0, 120.0], ldch=[100.0, 120.0])
    with pytest.raises(ValueError, match="LDCH: LDCH, ldch"):
        score(data)


def test_non_numeric_variable_raises() -> None:
    with pytest.raises(ValueError, match="must be numeric: LDCH"):
        score(_frame(LDCH=["100", "120"]))


def test_no_variable_found_raises() -> None:
    with pytest.raises(ValueError, match="No variable with a reference table"):
        score(_frame(Glucose=[5.0, 6.0]))


def test_known_variable_without_table_gives_na_and_warning() -> None:
    data = _frame(LDCH=[100.0, 120.0], tc=[180.0, 200.0])
    with pytest.warns(LipochartsWarning, match="No reference table .* for TC"):
        result = score(data)
    assert result["TC"].isna().all()


def test_requested_variables() -> None:
    data = _frame(LDCH=[100.0, 120.0], HDCH=[50.0, 60.0])
    with pytest.warns(LipochartsWarning) as record:
        result = score(data, variables=["ldch", "TPTG", "nonHDLC", "foo"])
    messages = " | ".join(str(w.message) for w in record)
    assert list(result.columns[-4:]) == ["LDCH", "TPTG", "nonHDLC", "foo"]
    assert "HDCH" not in result.columns
    assert result[["TPTG", "nonHDLC", "foo"]].isna().all().all()
    assert "not found in the input: TPTG" in messages
    assert "No reference table" in messages and "nonHDLC, foo" in messages


def test_missing_values_warn() -> None:
    data = _frame(LDCH=[100.0, np.nan])
    with pytest.warns(LipochartsWarning, match=r"LDCH \(1: B\)"):
        result = score(data, id_column="id")
    assert np.isnan(result["LDCH"].iloc[1])


# ---- Derived variables -----------------------------------------------------


def test_ldl5_ldl2_is_derived_from_components() -> None:
    data = _frame(L5PN=[200.0, 300.0], L2PN=[250.0, 200.0])
    result = score(data)
    expected = load_model().qps("LDL5_LDL2", [0.8, 1.5], [30, 45.5], ["male", "F"])
    np.testing.assert_array_equal(result["LDL5_LDL2"], expected)


def test_derived_with_missing_component_column_warns() -> None:
    data = _frame(L5PN=[200.0, 300.0])
    with pytest.warns(LipochartsWarning, match="missing component column.*L2PN"):
        result = score(data)
    assert result["LDL5_LDL2"].isna().all()
    assert result["L5PN"].notna().all()


def test_derived_with_missing_component_value_warns_once() -> None:
    data = _frame(L5PN=[200.0, np.nan], L2PN=[250.0, 200.0])
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        result = score(data, id_column="id")
    messages = [str(w.message) for w in record]
    assert any("LDL5_LDL2" in m and "1 sample(s) (B)" in m for m in messages)
    assert sum("LDL5_LDL2" in m for m in messages) == 1
    assert np.isnan(result["LDL5_LDL2"].iloc[1])


def test_derived_division_by_zero_warns() -> None:
    data = _frame(L5PN=[200.0, 300.0], L2PN=[250.0, 0.0])
    with pytest.warns(LipochartsWarning, match="infinite .*division by zero"):
        result = score(data)
    assert result["LDL5_LDL2"].iloc[1] == 1.0  # legacy: Inf is above q5


def test_requested_derived_without_components_warns() -> None:
    with pytest.warns(LipochartsWarning, match="missing component column"):
        result = score(_frame(LDCH=[100.0, 120.0]), variables=["LDL5_LDL2"])
    assert result["LDL5_LDL2"].isna().all()


def test_invalid_input_types() -> None:
    with pytest.raises(TypeError):
        score([1, 2, 3])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="empty"):
        score(pd.DataFrame())


def test_derived_given_alone_is_used_as_given() -> None:
    data = _frame(LDL5_LDL2=[0.8, 1.5])
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = score(data)
    expected = load_model().qps("LDL5_LDL2", [0.8, 1.5], [30, 45.5], ["male", "F"])
    np.testing.assert_array_equal(result["LDL5_LDL2"], expected)


def test_derived_given_and_consistent_is_silent() -> None:
    l5pn, l2pn = np.array([200.0, 300.0]), np.array([250.0, 210.0])
    ratio = l5pn / l2pn
    data = _frame(L5PN=l5pn, L2PN=l2pn, LDL5_LDL2=ratio * (1 + 1e-12))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = score(data)
    expected = load_model().qps("LDL5_LDL2", ratio, [30, 45.5], ["male", "F"])
    np.testing.assert_array_equal(result["LDL5_LDL2"], expected)  # computed value


def test_derived_given_and_inconsistent_raises() -> None:
    data = _frame(L5PN=[200.0, 300.0], L2PN=[250.0, 200.0], LDL5_LDL2=[0.8, 1.4])
    with pytest.raises(
        ValueError, match=r"differs from L5PN / L2PN .* 1 sample\(s\): B"
    ):
        score(data, id_column="id")


def test_derived_given_missing_value_is_computed() -> None:
    data = _frame(L5PN=[200.0, 300.0], L2PN=[250.0, 200.0], LDL5_LDL2=[0.8, np.nan])
    result = score(data)
    expected = load_model().qps("LDL5_LDL2", [0.8, 1.5], [30, 45.5], ["male", "F"])
    np.testing.assert_array_equal(result["LDL5_LDL2"], expected)


# ---- Required variables (report) -------------------------------------------


def test_missing_variables_none_for_bruker_report() -> None:
    table = read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML])
    assert missing_variables(table) == []


def test_missing_variables_lists_missing_and_underivable() -> None:
    table = read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML])
    assert missing_variables(table.drop(columns=["L2PN", "TPTG"])) == [
        "L2PN",
        "LDL5_LDL2",
        "TPTG",
    ]
    with_ratio = table.assign(ldl5_ldl2=1.0).drop(columns="L2PN")
    assert missing_variables(with_ratio) == ["L2PN"]


def test_missing_input_variables_name_only_input_columns() -> None:
    table = read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML])
    assert missing_input_variables(table.drop(columns=["L2PN", "TPTG"])) == [
        "L2PN",
        "TPTG",
    ]
    both = table.drop(columns=["L2PN", "L5PN"])
    assert missing_input_variables(both) == ["L2PN", "L5PN"]  # model order
    with_ratio = table.assign(ldl5_ldl2=1.0).drop(columns="L2PN")
    assert missing_input_variables(with_ratio) == ["L2PN"]
    assert missing_input_variables(table) == []


def test_include_model_id_column() -> None:
    data = _frame(LDCH=[100.0, 120.0])
    result = score(data, id_column="id", include_model_id=True)
    assert list(result.columns[:9]) == ["id", *COVARIATE_COLUMNS, "model_id"]
    assert (result["model_id"] == load_model().model_id).all()
    merged = result.merge(data[["id"]], on="id")
    assert "model_id" in merged.columns  # unlike attrs, survives merge
