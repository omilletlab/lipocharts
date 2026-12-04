"""Tests for lipocharts.models.

The mock-model tests port the testthat cases of labutils::compute_model_qps
(reference/r_lib/tests/testthat/test-qps_functions.R). The legacy mock had
only ages 20 and 90; here the same values are repeated for every age because
ReferenceModel requires a complete age grid.
"""

import shutil
from pathlib import Path

import numpy as np
import pytest

import lipocharts
from lipocharts.models import (
    DEFAULT_MODEL_ID,
    ReferenceModel,
    _load_model_dir,
    _models_root,
    list_models,
    load_model,
)


def _mock_rows(variable: str = "MET1", ages: range = range(20, 91)) -> list[dict]:
    return [
        {
            "variable": variable,
            "sex": sex,
            "age": age,
            "p1": 0.025, "p2": 0.25, "p3": 0.5, "p4": 0.75, "p5": 0.975,
            "q1": 10, "q2": 30, "q3": 50, "q4": 70, "q5": 90,
        }
        for sex in ("female", "male")
        for age in ages
    ]  # fmt: skip


@pytest.fixture(scope="module")
def mock_model() -> ReferenceModel:
    return ReferenceModel.from_rows("mock", _mock_rows())


# ---- Ported from labutils (testthat) ---------------------------------------


def test_compute_model_qps_cases(mock_model: ReferenceModel) -> None:
    result = mock_model.qps(
        "met1",  # lower case, model has MET1
        values=[50, 50, 90, 10],
        ages=[20, 15, 95, 20],
        sexes=["male", "female", "male", "male"],
        ids=["ID1", "ID2", "ID3", "ID4"],
    )
    # A: exact median; B: age 15 -> 20; C: age 95 -> 90, P97.5; D: P2.5.
    np.testing.assert_array_equal(result, [0.5, 0.5, 0.975, 0.025])


def test_missing_variable_raises(mock_model: ReferenceModel) -> None:
    # Legacy returned only the ids with a warning; at model level this is an
    # error. The tabular API will turn it into NA plus a warning.
    with pytest.raises(KeyError, match="no reference table for 'other_var'"):
        mock_model.qps("other_var", [999], 20, "male")


# ---- Packaged model --------------------------------------------------------


def test_list_models() -> None:
    assert list_models() == (DEFAULT_MODEL_ID,)


def test_load_model_is_cached_and_complete() -> None:
    model = load_model()
    assert model is load_model(DEFAULT_MODEL_ID)
    assert model is lipocharts.load_model()
    assert len(model.variables) == 113
    assert (model.age_min, model.age_max) == (20, 90)
    assert model.manifest["model_id"] == DEFAULT_MODEL_ID


def test_unknown_model_raises() -> None:
    with pytest.raises(ValueError, match="Unknown model 'nope'"):
        load_model("nope")


def test_model_arrays_are_read_only() -> None:
    model = load_model()
    with pytest.raises(ValueError, match="read-only"):
        model.quants[0, 0, 0, 0] = 1.0


def test_canonical_variable_ignores_case() -> None:
    model = load_model()
    assert model.canonical_variable("ldch") == "LDCH"
    assert model.canonical_variable("ldl5_ldl2") == "LDL5_LDL2"
    assert model.canonical_variable("nonHDLC") is None


def test_table_lookup() -> None:
    probs, quants = load_model().table("LDL5_LDL2", "M", 26)
    np.testing.assert_array_equal(probs, [0.1, 0.25, 0.5, 0.75, 0.9])
    assert np.all(np.diff(quants) > 0)


@pytest.mark.parametrize("age", [19, 91, 26.5])
def test_table_rejects_ages_outside_grid(age) -> None:
    with pytest.raises(ValueError, match="integer between 20 and 90"):
        load_model().table("LDCH", "male", age)


def test_scalar_age_and_sex_broadcast() -> None:
    model = load_model()
    a = model.qps("LDCH", [80, 100, 120], 26, "male")
    b = model.qps("LDCH", [80, 100, 120], [26] * 3, ["male"] * 3)
    np.testing.assert_array_equal(a, b)


def test_length_mismatch_raises() -> None:
    with pytest.raises(ValueError, match="Expected 1 or 3 ages"):
        load_model().qps("LDCH", [80, 100, 120], [26, 27], "male")


def test_unknown_sex_raises_with_sample_id() -> None:
    with pytest.raises(ValueError, match="S2: 'X'"):
        load_model().qps("LDCH", [80, 100], 30, ["male", "X"], ids=["S1", "S2"])


# ---- Table validation ------------------------------------------------------


def test_incomplete_grid_raises() -> None:
    rows = _mock_rows(ages=range(20, 91))
    del rows[5]
    with pytest.raises(ValueError, match="Incomplete model table: 1 missing"):
        ReferenceModel.from_rows("broken", rows)


def test_duplicate_row_raises() -> None:
    rows = _mock_rows()
    rows.append(dict(rows[0]))
    with pytest.raises(ValueError, match="Duplicated model row"):
        ReferenceModel.from_rows("broken", rows)


def test_variables_differing_only_in_case_raise() -> None:
    rows = _mock_rows("MET1") + _mock_rows("met1")
    with pytest.raises(ValueError, match="differ only in case"):
        ReferenceModel.from_rows("broken", rows)


def test_corrupted_table_is_detected(tmp_path: Path) -> None:
    source = Path(str(_models_root() / DEFAULT_MODEL_ID))
    target = tmp_path / DEFAULT_MODEL_ID
    shutil.copytree(source, target)
    csv_path = target / "quantiles.csv"
    content = csv_path.read_bytes()
    csv_path.write_bytes(content.replace(b"0.025", b"0.026", 1))
    with pytest.raises(ValueError, match="Checksum mismatch"):
        _load_model_dir(target, DEFAULT_MODEL_ID)
