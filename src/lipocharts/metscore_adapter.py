"""MetSCORE, computed by the ``metscore`` package.

lipocharts does not implement MetSCORE: it calls the ``metscore`` package
(``metscore.predict`` and ``metscore.predict_bruker_files``; the list of
required variables comes from ``metscore.parameters``).
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import metscore
import numpy as np
import pandas as pd
from metscore.parameters import load_parameters

from lipocharts.exceptions import LipochartsWarning
from lipocharts.variables import bruker_variables

METSCORE_COLUMN = "MetSCORE"


def metscore_from_table(
    data: pd.DataFrame, ids: Sequence[Any] | None = None
) -> pd.Series:
    """Compute MetSCORE for each row of a table.

    MetSCORE needs 15 metabolites (mmol/L, named as in the Bruker report,
    e.g. ``"Glucose"``) and 7 lipoproteins (mg/dL, Bruker codes). Lipoprotein
    columns are matched ignoring letter case; metabolite names must match
    exactly, as required by ``metscore``.

    Parameters
    ----------
    data
        One row per sample.
    ids
        Sample identifiers used in warnings. Defaults to the index.

    Returns
    -------
    pandas.Series
        MetSCORE (0-1) per row, named ``"MetSCORE"``. NA for rows with a
        missing input value.

    Raises
    ------
    ValueError
        If required MetSCORE variables are missing or invalid (raised by
        ``metscore``).

    Warns
    -----
    LipochartsWarning
        For rows left NA because an input value is missing.

    Examples
    --------
    >>> import pandas as pd
    >>> from lipocharts.resources import EXAMPLE_DATA_CSV
    >>> values = metscore_from_table(pd.read_csv(EXAMPLE_DATA_CSV))
    >>> values.name, len(values), bool(values.between(0, 1).all())
    ('MetSCORE', 10, True)
    """
    renamed = _bruker_names(data)
    required = list(load_parameters().variables)
    missing = missing_metscore_variables(data)
    if missing:
        raise ValueError(
            f"MetSCORE needs variables missing from the data: {', '.join(missing)}."
        )
    selected = renamed[required]
    if selected.columns.duplicated().any():
        raise ValueError("Several columns map to the same MetSCORE variable.")

    result = pd.Series(np.nan, index=data.index, name=METSCORE_COLUMN)
    labels = list(data.index) if ids is None else list(ids)
    complete = selected.notna().all(axis=1).to_numpy()
    if not complete.all():
        incomplete = [str(i) for i, ok in zip(labels, complete, strict=True) if not ok]
        shown = ", ".join(incomplete[:10]) + (" ..." if len(incomplete) > 10 else "")
        warnings.warn(
            f"MetSCORE is NA for {len(incomplete)} sample(s) with missing input "
            f"values: {shown}.",
            LipochartsWarning,
            stacklevel=2,
        )
    if complete.any():
        predicted = metscore.predict(selected.loc[complete])
        result.loc[complete] = predicted[METSCORE_COLUMN].to_numpy()
    return result


def missing_metscore_variables(data: pd.DataFrame) -> list[str]:
    """Return the MetSCORE input variables missing from a table.

    Matching follows `metscore_from_table`: lipoproteins ignoring letter case,
    metabolites by exact name.

    Parameters
    ----------
    data
        One row per sample.

    Returns
    -------
    list of str
        Missing variables, in the order of the MetSCORE model (empty if none
        is missing).
    """
    columns = set(_bruker_names(data).columns)
    return [v for v in load_parameters().variables if v not in columns]


def _bruker_names(data: pd.DataFrame) -> pd.DataFrame:
    """``data`` with lipoprotein columns renamed to their Bruker codes."""
    codes = {v.code.casefold(): v.code for v in bruker_variables()}
    return data.rename(
        columns=lambda c: codes.get(c.casefold(), c) if isinstance(c, str) else c
    )


def metscore_from_bruker(
    metabolites_xml: str | Path, lipoproteins_xml: str | Path
) -> float:
    """Compute MetSCORE from a pair of Bruker reports of the same sample.

    Parameters
    ----------
    metabolites_xml
        Bruker metabolite quantification report (``plasma_quant_report.xml``).
    lipoproteins_xml
        Bruker lipoprotein report (``lipo_results.xml``).

    Returns
    -------
    float
        MetSCORE (0-1).

    Raises
    ------
    FileNotFoundError, ValueError
        As raised by ``metscore.predict_bruker_files``: missing files,
        reports of different samples, missing variables or wrong units.
    """
    result = metscore.predict_bruker_files(metabolites_xml, lipoproteins_xml)
    return float(result[METSCORE_COLUMN].iloc[0])
