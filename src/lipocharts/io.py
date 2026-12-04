"""Reading and writing tables (CSV, and XLSX with the ``excel`` extra)."""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

import pandas as pd

TABLE_SUFFIXES = (".csv", ".xlsx")


def read_table(
    source: str | Path | BinaryIO, *, name: str | None = None
) -> pd.DataFrame:
    """Read a CSV or XLSX table (first sheet).

    Parameters
    ----------
    source
        ``.csv`` or ``.xlsx`` file, or a binary file-like object (for
        example an upload held in memory) with its contents.
    name
        File name used to choose the format when ``source`` is a file-like
        object. Defaults to its ``name`` attribute.

    Returns
    -------
    pandas.DataFrame

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the extension is not supported, or a file-like object has no name.
    ImportError
        For ``.xlsx`` without the ``excel`` extra (openpyxl).
    """
    if isinstance(source, str | Path):
        file = Path(source)
        if not file.is_file():
            raise FileNotFoundError(f"File not found: {file}")
        label = file
    else:
        label_text = name if name is not None else getattr(source, "name", None)
        if not label_text:
            raise ValueError("A file name is needed to tell CSV from XLSX.")
        label = Path(str(label_text))
    if _suffix(label) == ".csv":
        return pd.read_csv(source)
    _require_excel()
    return pd.read_excel(source)


def write_table(
    data: pd.DataFrame, path: str | Path, *, overwrite: bool = False
) -> Path:
    """Write a table as CSV or XLSX, chosen by the extension.

    CSV numbers are written with full precision (shortest exact form).

    Parameters
    ----------
    data
        Table to write (the index is not written).
    path
        Destination ``.csv`` or ``.xlsx`` file.
    overwrite
        Replace an existing file. By default an existing file is an error.

    Returns
    -------
    pathlib.Path
        The path written.

    Raises
    ------
    FileExistsError
        If the file exists and ``overwrite`` is False.
    ValueError
        If the extension is not supported.
    ImportError
        For ``.xlsx`` without the ``excel`` extra (openpyxl).
    """
    file = Path(path)
    suffix = _suffix(file)
    if file.exists() and not overwrite:
        raise FileExistsError(f"Output file already exists: {file}.")
    if suffix == ".csv":
        file.write_bytes(csv_bytes(data))
    else:
        _require_excel()
        data.to_excel(file, index=False)
    return file


def csv_bytes(data: pd.DataFrame) -> bytes:
    """A table as CSV bytes (UTF-8), as written by `write_table`.

    Parameters
    ----------
    data
        Table (the index is not written).

    Returns
    -------
    bytes
        The CSV file contents, numbers written with full precision.
    """
    return data.to_csv(index=False, lineterminator="\n").encode("utf-8")


def _suffix(file: Path) -> str:
    suffix = file.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        raise ValueError(
            f"Unsupported table format {file.suffix!r} for {file}; "
            f"use {' or '.join(TABLE_SUFFIXES)}."
        )
    return suffix


def _require_excel() -> None:
    try:
        import openpyxl  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "XLSX files need the 'excel' extra (openpyxl): "
            "install lipocharts with the 'excel' extra, or use CSV."
        ) from exc
