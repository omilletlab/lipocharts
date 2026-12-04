"""Assembling input tables: Bruker report pairs and per-sample metadata.

Shared by the command-line interface and the GUI, so that both pair Bruker
reports, add age and sex, and compute MetSCORE in the same way.
"""

from __future__ import annotations

import re
import warnings
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from lipocharts.bruker import classify_bruker_files, read_lipoprotein_reports
from lipocharts.exceptions import LipochartsWarning, MetscoreInputError
from lipocharts.metscore_adapter import (
    METSCORE_COLUMN,
    metscore_from_bruker,
    missing_metscore_variables,
)
from lipocharts.variables import bruker_variables

#: Sample id column of tables read from Bruker reports and of metadata tables.
SAMPLE_ID = "sample_id"

#: Columns of `BrukerInput.files`.
FILES_COLUMNS = (SAMPLE_ID, "lipoprotein_report", "metabolite_report", "status")

#: Values of the ``status`` column of `BrukerInput.files`.
PAIRED = "paired"
NO_METABOLITES = "no metabolite report"
NO_LIPOPROTEINS = "no lipoprotein report"


@dataclass(frozen=True, slots=True)
class BrukerInput:
    """Values read from Bruker reports, one row per lipoprotein report.

    Attributes
    ----------
    data
        ``sample_id`` followed by the 112 lipoprotein variables. Age and sex
        are not in Bruker reports: add them with `merge_metadata` or as
        columns.
    files
        One row per sample id found in the reports: ``sample_id``,
        ``lipoprotein_report`` and ``metabolite_report`` (file names, None
        if absent) and ``status`` (``"paired"``, ``"no metabolite report"``
        or ``"no lipoprotein report"``). For display.
    metscore
        MetSCORE per row of ``data`` (NaN for samples without a metabolite
        report), or None if MetSCORE was not requested.
    """

    data: pd.DataFrame
    files: pd.DataFrame
    metscore: pd.Series | None

    def metscore_for_report(self) -> pd.Series | bool:
        """MetSCORE as the ``metscore`` argument of the report functions.

        Returns
        -------
        pandas.Series or False
            The MetSCORE values, or False if MetSCORE was not requested.

        Raises
        ------
        MetscoreInputError
            If MetSCORE was requested and some sample has no metabolite
            report (the message lists them). Read the reports with
            ``metscore=False`` to make the reports without MetSCORE.
        """
        if self.metscore is None:
            return False
        missing = [
            str(sample)
            for sample, value in zip(self.data[SAMPLE_ID], self.metscore, strict=True)
            if pd.isna(value)
        ]
        if missing:
            raise MetscoreInputError(
                "MetSCORE needs the Bruker metabolite report "
                "(plasma_quant_report.xml) of each sample; missing for: "
                f"{', '.join(missing)}."
            )
        return self.metscore


def read_bruker_files(
    paths: Iterable[str | Path], *, metscore: bool = True
) -> BrukerInput:
    """Read Bruker lipoprotein and metabolite reports, paired by sample.

    Reports are identified by their content, not by their file names, and
    paired by sample name (without Bruker acquisition suffixes).

    Parameters
    ----------
    paths
        Bruker XML files of either type, in any order: one lipoprotein report
        (``lipo_results.xml``) per sample and, for MetSCORE, its metabolite
        report (``plasma_quant_report.xml``).
    metscore
        Compute MetSCORE for each sample with both reports. If False,
        metabolite reports are ignored (with a warning).

    Returns
    -------
    BrukerInput

    Raises
    ------
    FileNotFoundError
        If a file does not exist.
    ValueError
        If a file is not a supported Bruker report or is invalid, there is no
        lipoprotein report, two reports of the same type belong to the same
        sample, or (with ``metscore``) a metabolite report has no lipoprotein
        report of the same sample.

    Warns
    -----
    LipochartsWarning
        If ``metscore`` is False and metabolite reports were given.
    """
    files = [Path(p) for p in paths]
    return _read_bruker(files, metscore=metscore, names={f: f.name for f in files})


def read_bruker_uploads(
    uploads: Iterable[tuple[str, bytes]], *, metscore: bool = True
) -> BrukerInput:
    """Like `read_bruker_files`, for file contents held in memory.

    The Bruker reader works on files, so the contents are written to a
    temporary directory that is deleted as soon as they have been read, also
    when an error occurs. Messages name the files by their original names.

    Parameters
    ----------
    uploads
        ``(file name, contents)`` pairs, e.g. uploaded files.
    metscore
        As in `read_bruker_files`.

    Returns
    -------
    BrukerInput

    Raises
    ------
    ValueError
        As in `read_bruker_files`.
    """
    with TemporaryDirectory(prefix="lipocharts-") as directory:
        names: dict[Path, str] = {}
        for number, (name, contents) in enumerate(uploads):
            path = Path(directory) / _temporary_name(number, name)
            path.write_bytes(contents)
            names[path] = Path(name).name
        try:
            return _read_bruker(list(names), metscore=metscore, names=names)
        except (ValueError, FileNotFoundError) as exc:
            message = str(exc)
            for path, name in names.items():
                message = message.replace(str(path), name)
            message = message.replace(directory, "")
            # `from None` keeps the temporary paths out of the traceback.
            raise type(exc)(message) from None


def _temporary_name(number: int, name: str) -> str:
    """Safe, unique file name for an upload (its own name is kept for messages)."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._")[:60]
    return f"{number:04d}_{stem or 'report'}.xml"


def _read_bruker(
    files: list[Path], *, metscore: bool, names: Mapping[Path, str]
) -> BrukerInput:
    lipoproteins, metabolites = classify_bruker_files(files)
    if not lipoproteins:
        raise ValueError("No Bruker lipoprotein report among the inputs.")
    if metscore:
        without_pair = sorted(set(metabolites) - set(lipoproteins))
        if without_pair:
            raise ValueError(
                "Metabolite report(s) without a lipoprotein report for sample(s): "
                f"{', '.join(without_pair)}."
            )
    elif metabolites:
        warnings.warn(
            "Metabolite reports ignored (MetSCORE not computed): "
            f"{', '.join(sorted(metabolites))}.",
            LipochartsWarning,
            stacklevel=3,
        )

    data = read_lipoprotein_reports(list(lipoproteins.values()))
    values = None
    if metscore:
        values = pd.Series(
            [
                metscore_from_bruker(metabolites[s], lipoproteins[s])
                if s in metabolites
                else np.nan
                for s in data[SAMPLE_ID]
            ],
            index=data.index,
            name=METSCORE_COLUMN,
            dtype=float,
        )
    return BrukerInput(
        data=data,
        files=_files_table(lipoproteins, metabolites, names),
        metscore=values,
    )


def _files_table(
    lipoproteins: Mapping[str, Path],
    metabolites: Mapping[str, Path],
    names: Mapping[Path, str],
) -> pd.DataFrame:
    samples = list(lipoproteins) + sorted(set(metabolites) - set(lipoproteins))
    rows = []
    for sample in samples:
        lipo, meta = lipoproteins.get(sample), metabolites.get(sample)
        if lipo and meta:
            status = PAIRED
        else:
            status = NO_METABOLITES if lipo else NO_LIPOPROTEINS
        rows.append(
            (
                sample,
                names[lipo] if lipo else None,
                names[meta] if meta else None,
                status,
            )
        )
    return pd.DataFrame(rows, columns=list(FILES_COLUMNS))


def merge_metadata(
    data: pd.DataFrame,
    metadata: pd.DataFrame,
    *,
    source: str | None = None,
) -> pd.DataFrame:
    """Add the age and sex of each sample from a metadata table.

    Parameters
    ----------
    data
        Table with a ``sample_id`` column (e.g. `BrukerInput.data`).
    metadata
        Table with a ``sample_id`` column and, usually, ``age`` and ``sex``
        (one row per sample). Other columns are ignored.
    source
        Where the metadata come from (e.g. a file name), used in messages.

    Returns
    -------
    pandas.DataFrame
        ``data`` with the ``age`` and ``sex`` columns of ``metadata`` added.

    Raises
    ------
    ValueError
        If ``metadata`` has no ``sample_id`` column, repeats sample ids, or
        lacks a sample of ``data``.

    Warns
    -----
    LipochartsWarning
        For metadata rows whose sample is not in ``data`` (they are ignored).
    """
    name = f"Metadata file {source}" if source else "Metadata"
    if SAMPLE_ID not in metadata.columns:
        raise ValueError(f"{name} has no {SAMPLE_ID!r} column.")
    columns = [c for c in (SAMPLE_ID, "age", "sex") if c in metadata.columns]
    metadata = metadata[columns].assign(**{SAMPLE_ID: metadata[SAMPLE_ID].astype(str)})
    duplicated = metadata[SAMPLE_ID][metadata[SAMPLE_ID].duplicated()]
    if len(duplicated):
        raise ValueError(
            f"{name} repeats sample ids: {', '.join(duplicated.unique())}."
        )
    data_ids = data[SAMPLE_ID].astype(str)
    without = sorted(set(data_ids) - set(metadata[SAMPLE_ID]))
    if without:
        where = f" in {source}" if source else ""
        raise ValueError(f"No metadata{where} for sample(s): {', '.join(without)}.")
    unused = sorted(set(metadata[SAMPLE_ID]) - set(data_ids))
    if unused:
        warnings.warn(
            f"Metadata rows without a Bruker report ignored: {', '.join(unused)}.",
            LipochartsWarning,
            stacklevel=2,
        )
    return data.merge(metadata, on=SAMPLE_ID, how="left", validate="one_to_one")


def table_template(*, metscore: bool = True) -> pd.DataFrame:
    """Return an empty input table with the columns the report needs.

    Columns: ``sample_id``, ``age``, ``sex``, the 112 Bruker lipoprotein
    variables (``LDL5_LDL2`` is derived from ``L5PN`` and ``L2PN``) and, with
    ``metscore``, the metabolites MetSCORE needs (mmol/L, named as in the
    Bruker report). Lipoproteins in mg/dL, particle numbers in nmol/L, as in
    the Bruker report.

    Parameters
    ----------
    metscore
        Include the MetSCORE metabolite columns.

    Returns
    -------
    pandas.DataFrame
        A table with those columns and no rows.

    Examples
    --------
    >>> template = table_template()
    >>> list(template.columns[:4])
    ['sample_id', 'age', 'sex', 'ABA1']
    >>> len(template)
    0
    """
    columns = [SAMPLE_ID, "age", "sex", *(v.code for v in bruker_variables())]
    if metscore:
        columns += missing_metscore_variables(pd.DataFrame(columns=columns))
    return pd.DataFrame(columns=columns)
