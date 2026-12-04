"""Tests for table reading and writing."""

import builtins
from pathlib import Path

import pandas as pd
import pytest

from lipocharts.io import read_table, write_table


def test_csv_round_trip_is_exact_and_deterministic(tmp_path: Path) -> None:
    data = pd.DataFrame({"id": ["a", "b"], "x": [0.1 + 0.2, 1 / 3]})
    first = write_table(data, tmp_path / "a.csv")
    second = write_table(data, tmp_path / "b.csv")
    assert first.read_bytes() == second.read_bytes()
    pd.testing.assert_frame_equal(read_table(first), data)


def test_unsupported_extension(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"Unsupported table format '\.txt'"):
        write_table(pd.DataFrame({"x": [1]}), tmp_path / "out.txt")
    path = tmp_path / "in.txt"
    path.write_text("x\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported"):
        read_table(path)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_table(tmp_path / "nope.csv")


def test_existing_file_is_protected(tmp_path: Path) -> None:
    path = tmp_path / "out.csv"
    path.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        write_table(pd.DataFrame({"x": [1]}), path)
    assert path.read_text(encoding="utf-8") == "keep"


def test_xlsx_without_openpyxl(tmp_path: Path, monkeypatch) -> None:
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(ImportError, match="'excel' extra"):
        write_table(pd.DataFrame({"x": [1]}), tmp_path / "out.xlsx")


def test_read_table_from_memory(tmp_path: Path) -> None:
    import io

    data = pd.DataFrame({"id": ["a"], "x": [0.5]})
    path = write_table(data, tmp_path / "t.csv")
    upload = io.BytesIO(path.read_bytes())
    upload.name = "upload.csv"
    pd.testing.assert_frame_equal(read_table(upload), data)
    pd.testing.assert_frame_equal(
        read_table(io.BytesIO(path.read_bytes()), name="t.csv"), data
    )
    with pytest.raises(ValueError, match="file name is needed"):
        read_table(io.BytesIO(path.read_bytes()))
    with pytest.raises(ValueError, match="Unsupported"):
        read_table(io.BytesIO(b"x"), name="t.txt")


def test_csv_bytes_match_written_file(tmp_path: Path) -> None:
    from lipocharts.io import csv_bytes

    data = pd.DataFrame({"id": ["a", "b"], "x": [0.1 + 0.2, 1 / 3]})
    assert csv_bytes(data) == write_table(data, tmp_path / "t.csv").read_bytes()
