"""Numerical validation against the original legacy R code.

Fixtures in tests/fixtures/golden/ are produced by scripts/r/make_golden_qps.R,
which calls the original labutils functions on the legacy .rds tables. The
Python results use the exported CSV tables, so these tests validate the export
and the QPS implementation together. Results must be bit-identical to R (NaN
where R gives NA); no tolerance is applied.
"""

import csv
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pytest

from lipocharts.models import load_model
from lipocharts.qps import quantile_position

GOLDEN_DIR = Path(__file__).parent / "fixtures" / "golden"


def _read_csv(name: str) -> list[dict[str, str]]:
    with (GOLDEN_DIR / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _number(text: str) -> float:
    return math.nan if text == "" else float(text)


def test_qps_grid_matches_legacy_compute_qps() -> None:
    rows = _read_csv("qps_grid.csv")
    assert len(rows) == 113 * 2 * 3 * 18

    model = load_model()
    groups: dict[tuple[str, str, int], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["variable"], row["sex"], int(row["age"]))].append(row)

    expected, actual = [], []
    for (variable, sex, age), group in groups.items():
        probs, quants = model.table(variable, sex, age)
        x = [_number(row["x"]) for row in group]
        actual.extend(quantile_position(x, probs, quants))
        expected.extend(_number(row["qps"]) for row in group)

    np.testing.assert_array_equal(actual, expected)


def test_synthetic_dataset_matches_legacy_compute_model_qps() -> None:
    inputs = _read_csv("synthetic_input.csv")
    golden = {
        (row["cic_id"], row["column"]): _number(row["qps"])
        for row in _read_csv("synthetic_qps.csv")
    }
    ids = [row["cic_id"] for row in inputs]
    ages = [float(row["age"]) for row in inputs]
    sexes = [row["sex"] for row in inputs]
    columns = [c for c in inputs[0] if c not in {"cic_id", "sex", "age"}]
    assert len(columns) == 113

    model = load_model()
    expected, actual = [], []
    for column in columns:
        values = [_number(row[column]) for row in inputs]
        actual.extend(model.qps(column, values, ages, sexes, ids=ids))
        expected.extend(golden[(i, column)] for i in ids)

    assert len(expected) == len(golden)
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("name", ["qps_grid.csv", "synthetic_qps.csv"])
def test_golden_files_cover_tails_and_missing(name: str) -> None:
    values = [_number(row["qps"]) for row in _read_csv(name)]
    assert any(math.isnan(v) for v in values)
    assert 0.0 in values
    assert 1.0 in values
