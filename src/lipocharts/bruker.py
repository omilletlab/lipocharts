"""Reading Bruker B.I.LISA lipoprotein reports (``lipo_results.xml``).

XML parsing is delegated to ``metscore.bruker.read_bruker_report``, which
takes ``rawConc`` when present and ``value`` otherwise (the same rule as the
legacy R workflow). This module is the single point of contact with that
part of metscore, which is not in metscore's public ``__all__``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from metscore.bruker import normalize_bruker_sample_name, read_bruker_report

from lipocharts.variables import bruker_variables


@dataclass(frozen=True, slots=True)
class LipoproteinReport:
    """Values of one Bruker lipoprotein report.

    Attributes
    ----------
    sample_id
        Sample name with Bruker acquisition suffixes removed.
    values
        The 112 B.I.LISA variables by code; NaN where the report gives no
        numeric value.
    path
        File the report was read from.
    """

    sample_id: str
    values: Mapping[str, float]
    path: Path


def read_lipoprotein_report(path: str | Path) -> LipoproteinReport:
    """Read a Bruker B.I.LISA lipoprotein report.

    Parameters
    ----------
    path
        Path to ``lipo_results.xml``.

    Returns
    -------
    LipoproteinReport

    Raises
    ------
    FileNotFoundError
        If the file does not exist.
    ValueError
        If the file is not a lipoprotein report, lacks any of the 112
        variables, or reports a unit different from the expected one.
    """
    file = Path(path)
    report = read_bruker_report(file)
    if report.report_type != "lipoproteins":
        raise ValueError(
            f"{file} is not a Bruker lipoprotein (B.I.LISA) report; "
            f"found a {report.report_type} report."
        )

    expected = bruker_variables()
    missing = [v.code for v in expected if v.code not in report.parameters]
    if missing:
        raise ValueError(
            f"{file} lacks {len(missing)} lipoprotein variable(s): "
            f"{', '.join(missing)}."
        )

    wrong_units = []
    values: dict[str, float] = {}
    for variable in expected:
        parameter = report.parameters[variable.code]
        unit = parameter.unit or ""  # unitless ratios are reported as "-/-"
        if unit != variable.unit:
            wrong_units.append(
                f"{variable.code}: {unit or 'none'!r} (expected "
                f"{variable.unit or 'none'!r})"
            )
        values[variable.code] = (
            math.nan if parameter.value is None else float(parameter.value)
        )
    if wrong_units:
        raise ValueError(f"{file} has unexpected units: {'; '.join(wrong_units)}.")

    return LipoproteinReport(
        sample_id=normalize_bruker_sample_name(report.sample_name),
        values=values,
        path=file,
    )


def read_lipoprotein_reports(paths: Iterable[str | Path]) -> pd.DataFrame:
    """Read several Bruker lipoprotein reports into a table.

    Parameters
    ----------
    paths
        Paths to ``lipo_results.xml`` files, one per sample.

    Returns
    -------
    pandas.DataFrame
        One row per report: ``sample_id`` followed by the 112 variables.

    Raises
    ------
    ValueError
        If no path is given, a report is invalid (see
        `read_lipoprotein_report`), or two reports have the same sample id.

    Examples
    --------
    >>> from lipocharts.resources import EXAMPLE_LIPOPROTEINS_XML
    >>> read_lipoprotein_reports([EXAMPLE_LIPOPROTEINS_XML]).shape
    (1, 113)
    """
    reports = [read_lipoprotein_report(path) for path in paths]
    if not reports:
        raise ValueError("No Bruker lipoprotein report given.")
    seen: dict[str, Path] = {}
    for report in reports:
        if report.sample_id in seen:
            raise ValueError(
                f"Sample id {report.sample_id!r} appears in {seen[report.sample_id]} "
                f"and {report.path}."
            )
        seen[report.sample_id] = report.path
    # r.values is LipoproteinReport.values (a dict), not pandas .values.
    rows = [{"sample_id": r.sample_id, **r.values} for r in reports]  # noqa: PD011
    return pd.DataFrame(rows)


def classify_bruker_files(
    paths: Iterable[str | Path],
) -> tuple[dict[str, Path], dict[str, Path]]:
    """Split Bruker XML files into lipoprotein and metabolite reports.

    Parameters
    ----------
    paths
        Bruker XML files of either type, in any order.

    Returns
    -------
    tuple of dict
        ``(lipoproteins, metabolites)``, each mapping the sample id (sample
        name without Bruker acquisition suffixes) to its file.

    Raises
    ------
    ValueError
        If a file is not a supported Bruker report, or two files of the same
        type belong to the same sample.
    """
    found: dict[str, dict[str, Path]] = {"lipoproteins": {}, "metabolites": {}}
    for path in paths:
        file = Path(path)
        report = read_bruker_report(file)
        sample_id = normalize_bruker_sample_name(report.sample_name)
        by_sample = found[report.report_type]
        if sample_id in by_sample:
            raise ValueError(
                f"Two {report.report_type} reports for sample {sample_id!r}: "
                f"{by_sample[sample_id]} and {file}."
            )
        by_sample[sample_id] = file
    return found["lipoproteins"], found["metabolites"]
