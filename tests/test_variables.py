"""Tests for the variable dictionary loader."""

import pytest

from lipocharts import load_variables
from lipocharts.variables import bruker_variables


def test_load_variables() -> None:
    variables = load_variables()
    assert len(variables) == 128
    assert variables["LDCH"].unit == "mg/dL"
    assert variables["LDL5_LDL2"].formula == "L5PN / L2PN"
    assert load_variables() is variables
    with pytest.raises(TypeError):
        variables["X"] = variables["LDCH"]  # type: ignore[index]


def test_bruker_variables() -> None:
    codes = [v.code for v in bruker_variables()]
    assert len(codes) == 112
    assert codes == sorted(codes)
    assert "LDL5_LDL2" not in codes
