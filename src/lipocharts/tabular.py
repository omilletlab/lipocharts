"""Tabular API: quantile position scores for a pandas DataFrame."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from lipocharts.covariates import AgeResolution, normalize_sex, resolve_age
from lipocharts.derived import DERIVED_VARIABLES, compute_derived
from lipocharts.exceptions import LipochartsWarning
from lipocharts.models import ReferenceModel, load_model
from lipocharts.variables import load_variables

#: Covariate columns at the start of the output of `score`, after the id.
COVARIATE_COLUMNS = (
    "sex",
    "sex_assumed",
    "age",
    "age_used",
    "age_truncated",
    "age_clamped",
    "age_assumed",
)

_MAX_REPORTED = 10

#: Relative tolerance when a derived column given in the input is compared
#: with the value computed from its components (floating-point precision).
DERIVED_RTOL = 1e-9


@dataclass(frozen=True, slots=True)
class ScoredData:
    """Intermediate results of `score`, aligned with the input rows.

    Attributes
    ----------
    ids
        Sample identifiers (the id column, or the DataFrame index).
    covariates
        The `COVARIATE_COLUMNS`.
    values
        Values scored, by canonical code (input values and derived ones).
    qps
        Quantile position scores, by canonical code.
    model
        Reference model used.
    """

    ids: list[Any]
    covariates: pd.DataFrame
    values: pd.DataFrame
    qps: pd.DataFrame
    model: ReferenceModel


def score(
    data: pd.DataFrame,
    *,
    id_column: str | None = None,
    age_column: str = "age",
    sex_column: str = "sex",
    assume_age: float | None = None,
    assume_sex: str | None = None,
    variables: Sequence[str] | None = None,
    model: ReferenceModel | str | None = None,
    include_model_id: bool = False,
) -> pd.DataFrame:
    """Compute quantile position scores (QPS) for every sample in a table.

    Each row is one sample. Variable columns are matched to the reference
    tables by name, ignoring letter case (``ldch`` and ``LDCH`` both match
    ``LDCH``). Columns that are not known variables are ignored. Derived
    variables (``LDL5_LDL2 = L5PN / L2PN``) are always computed when all their
    components are present; a derived column given as well must agree with
    the computed values (error otherwise). A derived column given without its
    components is used as given.

    Parameters
    ----------
    data
        One row per sample with age, sex and variable columns.
    id_column
        Column with sample identifiers, copied to the output and used in
        messages. If None, the DataFrame index is used in messages.
    age_column, sex_column
        Names of the age (years) and sex columns.
    assume_age, assume_sex
        Value to assume for all samples, only when the corresponding column
        is absent. The output records it in ``age_assumed``/``sex_assumed``.
    variables
        Variables to score. If None, every variable with a reference table
        that is present in ``data`` (or derivable from it). Requested
        variables that are absent, or have no reference table, give NA plus
        a warning.
    model
        Reference model, or its id. Defaults to the packaged default model.
    include_model_id
        Add a ``model_id`` column after the covariates. The id is always in
        ``attrs["model_id"]``, but pandas drops ``attrs`` in operations such
        as ``concat`` or ``merge``; the column survives them.

    Returns
    -------
    pandas.DataFrame
        Same index as ``data``. Columns: the id column (if given), then
        `COVARIATE_COLUMNS`, then ``model_id`` (if ``include_model_id``), then
        one QPS column per variable, named by its
        canonical code. ``age`` is the age given, ``age_used`` the integer
        age of the reference table used (legacy semantics: truncated and
        limited to the model's range); ``age_truncated``, ``age_clamped``,
        ``age_assumed`` and ``sex_assumed`` flag how it was obtained.
        ``attrs["model_id"]`` holds the model id.

    Raises
    ------
    TypeError
        If ``data`` is not a DataFrame.
    ValueError
        If ``data`` is empty or has duplicated column names; if age or sex
        is missing, invalid, or both given and assumed; if two columns map to
        the same variable; if a variable column is not numeric; if a derived
        column disagrees with its components; or if no variable with a
        reference table is found.

    Warns
    -----
    LipochartsWarning
        For NA results: requested variables absent or without a reference
        table, known variables without a reference table, derived variables
        with missing components, and missing input values.

    Examples
    --------
    >>> import pandas as pd
    >>> data = pd.DataFrame({
    ...     "id": ["a", "b"], "age": [45, 60], "sex": ["female", "M"],
    ...     "LDCH": [100.0, 140.0],
    ... })
    >>> result = score(data, id_column="id")
    >>> list(result.columns)  # doctest: +NORMALIZE_WHITESPACE
    ['id', 'sex', 'sex_assumed', 'age', 'age_used', 'age_truncated',
     'age_clamped', 'age_assumed', 'LDCH']
    >>> result["LDCH"].round(2).tolist()
    [0.34, 0.7]
    """
    scored = score_frames(
        data,
        id_column=id_column,
        age_column=age_column,
        sex_column=sex_column,
        assume_age=assume_age,
        assume_sex=assume_sex,
        variables=variables,
        model=model,
    )
    return score_table(
        data, scored, id_column=id_column, include_model_id=include_model_id
    )


def score_table(
    data: pd.DataFrame,
    scored: ScoredData,
    *,
    id_column: str | None = None,
    include_model_id: bool = False,
) -> pd.DataFrame:
    """Assemble the output of `score` from the result of `score_frames`.

    Parameters
    ----------
    data
        Table given to `score_frames`.
    scored
        Its result.
    id_column, include_model_id
        As in `score`.
    """
    parts = [scored.covariates, scored.qps]
    if include_model_id:
        model_column = pd.DataFrame(
            {"model_id": scored.model.model_id}, index=data.index
        )
        parts.insert(1, model_column)
    if id_column is not None:
        parts.insert(0, data[[id_column]])
    result = pd.concat(parts, axis=1)
    result.attrs["model_id"] = scored.model.model_id
    return result


def score_frames(
    data: pd.DataFrame,
    *,
    id_column: str | None = None,
    age_column: str = "age",
    sex_column: str = "sex",
    assume_age: float | None = None,
    assume_sex: str | None = None,
    variables: Sequence[str] | None = None,
    model: ReferenceModel | str | None = None,
) -> ScoredData:
    """Like `score`, but return the parts separately (see `ScoredData`).

    Used by the report, which also needs the values (including derived
    ones). Parameters, errors and warnings are those of `score`.
    """
    _validate_frame(data)
    reference = _resolve_model(model)

    if id_column is not None and id_column not in data.columns:
        raise ValueError(f"Id column {id_column!r} not found in data.")
    ids = list(data[id_column]) if id_column is not None else list(data.index)

    resolution, age_assumed = _ages(data, age_column, assume_age, reference, ids)
    sexes, sex_assumed = _sexes(data, sex_column, assume_sex, ids)
    covariates = pd.DataFrame(
        {
            "sex": sexes,
            "sex_assumed": sex_assumed,
            "age": resolution.age_input,
            "age_used": resolution.age_used,
            "age_truncated": resolution.truncated,
            "age_clamped": resolution.clamped,
            "age_assumed": age_assumed,
        },
        index=data.index,
    )

    reserved = {c for c in (id_column, age_column, sex_column) if c is not None}
    values, no_table = _match_columns(data, reference, reserved)
    values, computed = _add_derived(values, reference, variables, ids)
    selected, absent = _select(values, no_table, reference, variables)

    nan_column = np.full(len(data), np.nan)
    qps = pd.DataFrame(
        {
            code: (
                reference._qps_resolved(
                    code,
                    values[code].to_numpy(dtype=float),
                    resolution.age_used,
                    sexes,
                )
                if code in values.columns
                else nan_column
            )
            for code in selected
        },
        index=data.index,
    )
    # Computed derived variables already warned about missing components.
    _warn_missing_values(values, selected, [*absent, *computed], ids)
    return ScoredData(
        ids=ids,
        covariates=covariates,
        values=values,
        qps=qps,
        model=reference,
    )


def missing_variables(
    data: pd.DataFrame, *, model: ReferenceModel | str | None = None
) -> list[str]:
    """Return the model variables that cannot be scored from ``data``.

    A variable is available if a column matches it (ignoring letter case) or,
    for a derived variable, if all its components are available. The report
    requires every variable of the model (the 113 phase-1 variables) and uses
    this function to name the missing ones.

    Parameters
    ----------
    data
        Input table, as for `score`.
    model
        Reference model, or its id. Defaults to the packaged default model.

    Returns
    -------
    list of str
        Canonical codes of the missing variables, in model order (empty if
        none is missing).
    """
    reference = _resolve_model(model)
    available = {
        reference.canonical_variable(column)
        for column in data.columns
        if isinstance(column, str)
    }
    for code, spec in DERIVED_VARIABLES.items():
        if all(component in available for component in spec.components):
            available.add(code)
    return [code for code in reference.variables if code not in available]


def missing_input_variables(
    data: pd.DataFrame, *, model: ReferenceModel | str | None = None
) -> list[str]:
    """Return the input columns to add so that every model variable is scored.

    Like `missing_variables`, but a missing derived variable (``LDL5_LDL2``)
    is replaced by its missing components, since it is computed from them.

    Parameters
    ----------
    data
        Input table, as for `score`.
    model
        Reference model, or its id. Defaults to the packaged default model.

    Returns
    -------
    list of str
        Canonical codes of the missing input variables, in model order (empty
        if none is missing).

    Examples
    --------
    >>> import pandas as pd
    >>> from lipocharts.variables import bruker_variables
    >>> codes = [v.code for v in bruker_variables() if v.code != "L2PN"]
    >>> missing_variables(pd.DataFrame(columns=codes))
    ['L2PN', 'LDL5_LDL2']
    >>> missing_input_variables(pd.DataFrame(columns=codes))
    ['L2PN']
    """
    missing = missing_variables(data, model=model)
    present = {
        _resolve_model(model).canonical_variable(column)
        for column in data.columns
        if isinstance(column, str)
    }
    inputs: list[str] = []
    for code in missing:
        spec = DERIVED_VARIABLES.get(code)
        needed = [c for c in spec.components if c not in present] if spec else [code]
        inputs += [c for c in needed if c not in inputs]
    return inputs


# ---- Validation and covariates ---------------------------------------------


def _validate_frame(data: pd.DataFrame) -> None:
    if not isinstance(data, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame.")
    if data.empty:
        raise ValueError("Input DataFrame cannot be empty.")
    duplicated = data.columns[data.columns.duplicated()].unique()
    if len(duplicated):
        names = ", ".join(map(str, duplicated))
        raise ValueError(f"Duplicate column names are not allowed: {names}.")


def _resolve_model(model: ReferenceModel | str | None) -> ReferenceModel:
    if isinstance(model, ReferenceModel):
        return model
    return load_model() if model is None else load_model(model)


def _ages(
    data: pd.DataFrame,
    column: str,
    assume: float | None,
    model: ReferenceModel,
    ids: list[Any],
) -> tuple[AgeResolution, np.ndarray]:
    n = len(data)
    if assume is not None:
        if column in data.columns:
            raise ValueError(
                f"assume_age cannot be used: data has an age column {column!r}. "
                "Assumed values are only allowed when the column is absent."
            )
        resolution = resolve_age([assume] * n, model.age_min, model.age_max, ids)
        return resolution, np.ones(n, dtype=bool)
    if column not in data.columns:
        raise ValueError(
            f"Age column {column!r} not found. Age is required for every "
            "sample; give the column or an explicit assumed age (assume_age)."
        )
    resolution = resolve_age(data[column].tolist(), model.age_min, model.age_max, ids)
    return resolution, np.zeros(n, dtype=bool)


def _sexes(
    data: pd.DataFrame,
    column: str,
    assume: str | None,
    ids: list[Any],
) -> tuple[np.ndarray, np.ndarray]:
    n = len(data)
    if assume is not None:
        if column in data.columns:
            raise ValueError(
                f"assume_sex cannot be used: data has a sex column {column!r}. "
                "Assumed values are only allowed when the column is absent."
            )
        return normalize_sex([assume] * n, ids), np.ones(n, dtype=bool)
    if column not in data.columns:
        raise ValueError(
            f"Sex column {column!r} not found. Sex is required for every "
            "sample; give the column or an explicit assumed sex (assume_sex)."
        )
    return normalize_sex(data[column].tolist(), ids), np.zeros(n, dtype=bool)


# ---- Variables -------------------------------------------------------------


def _match_columns(
    data: pd.DataFrame,
    model: ReferenceModel,
    reserved: set[str],
) -> tuple[pd.DataFrame, list[str]]:
    """Map input columns to canonical codes through an explicit name map.

    Returns the matched values and the known variables (from variables.csv)
    present in the input but without a table in the model.
    """
    dictionary = {code.casefold(): code for code in load_variables()}
    matches: dict[str, list[str]] = {}
    no_table: list[str] = []
    for column in data.columns:
        if not isinstance(column, str) or column in reserved:
            continue
        canonical = model.canonical_variable(column)
        if canonical is not None:
            matches.setdefault(canonical, []).append(column)
        elif column.casefold() in dictionary:
            no_table.append(dictionary[column.casefold()])

    clashes = {code: cols for code, cols in matches.items() if len(cols) > 1}
    if clashes:
        detail = "; ".join(
            f"{code}: {', '.join(cols)}" for code, cols in clashes.items()
        )
        raise ValueError(f"Several columns map to the same variable: {detail}.")

    not_numeric = [
        cols[0]
        for cols in matches.values()
        if not is_numeric_dtype(data[cols[0]]) or is_bool_dtype(data[cols[0]])
    ]
    if not_numeric:
        raise ValueError(f"Variable columns must be numeric: {', '.join(not_numeric)}.")

    values = pd.DataFrame(
        {code: data[cols[0]].astype(float) for code, cols in matches.items()},
        index=data.index,
    )
    return values, sorted(set(no_table))


def _add_derived(
    values: pd.DataFrame,
    model: ReferenceModel,
    requested: Sequence[str] | None,
    ids: list[Any],
) -> tuple[pd.DataFrame, list[str]]:
    """Add derived variables; return the values and the codes computed.

    Rules for each derived variable (e.g. LDL5_LDL2 = L5PN / L2PN):

    - all components present: always computed from them; if the input also
      has the derived column, its values must agree (`DERIVED_RTOL`) wherever
      both are available, otherwise an error lists the samples;
    - only the derived column present: used as given;
    - otherwise computed (NA plus a warning for the missing components) when
      requested explicitly, or by default when some component is present.
    """
    requested_codes = (
        {model.canonical_variable(name) for name in requested} if requested else set()
    )
    to_compute = []
    for code, spec in DERIVED_VARIABLES.items():
        if code not in model.variables:
            continue
        present = [c for c in spec.components if c in values.columns]
        if len(present) == len(spec.components):
            to_compute.append(code)
        elif code in values.columns:
            continue  # only the derived value is available: used as given
        elif code in requested_codes or (requested is None and present):
            to_compute.append(code)
    if not to_compute:
        return values, []

    derived = compute_derived(values, to_compute, ids)
    for code in to_compute:
        if code in values.columns:
            _check_consistent(code, values[code], derived[code], ids)
    values = values.drop(columns=[c for c in to_compute if c in values.columns])
    return pd.concat([values, derived], axis=1), to_compute


def _check_consistent(
    code: str, given: pd.Series, computed: pd.Series, ids: list[Any]
) -> None:
    both = given.notna().to_numpy() & computed.notna().to_numpy()
    close = np.isclose(
        given.to_numpy(dtype=float),
        computed.to_numpy(dtype=float),
        rtol=DERIVED_RTOL,
        atol=0.0,
    )
    differ = both & ~close
    if differ.any():
        samples = [str(i) for i, d in zip(ids, differ, strict=True) if d]
        shown = ", ".join(samples[:_MAX_REPORTED])
        extra = len(samples) - _MAX_REPORTED
        raise ValueError(
            f"The input column {code} differs from {DERIVED_VARIABLES[code].formula} "
            f"computed from its components for {len(samples)} sample(s): {shown}"
            f"{f' and {extra} more' if extra > 0 else ''}. Remove the {code} "
            "column or correct the values."
        )


def _select(
    values: pd.DataFrame,
    no_table: list[str],
    model: ReferenceModel,
    requested: Sequence[str] | None,
) -> tuple[list[str], list[str]]:
    """Return the output variables (model order) and those that will be NA."""
    if requested is None:
        selected = [code for code in model.variables if code in values.columns]
        if not selected:
            raise ValueError(
                "No variable with a reference table found in the data columns "
                f"(model {model.model_id!r})."
            )
        if no_table:
            _warn(
                f"No reference table in model {model.model_id!r} for "
                f"{', '.join(no_table)}: QPS is NA."
            )
        return [*selected, *no_table], list(no_table)

    dictionary = {code.casefold(): code for code in load_variables()}
    selected, absent, without_table = [], [], []
    for name in requested:
        canonical = model.canonical_variable(name)
        if canonical is None:
            code = dictionary.get(name.casefold(), name)
            without_table.append(code)
            selected.append(code)
        else:
            selected.append(canonical)
            if canonical not in values.columns:
                absent.append(canonical)
    if without_table:
        _warn(
            f"No reference table in model {model.model_id!r} for "
            f"{', '.join(without_table)}: QPS is NA."
        )
    if absent:
        _warn(f"Variables not found in the input: {', '.join(absent)}. QPS is NA.")
    return selected, [*without_table, *absent]


def _warn_missing_values(
    values: pd.DataFrame,
    selected: list[str],
    already_reported: list[str],
    ids: list[Any],
) -> None:
    details = []
    for code in selected:
        if code in already_reported or code not in values.columns:
            continue
        missing = values[code].isna().to_numpy()
        if missing.any():
            samples = [str(i) for i, m in zip(ids, missing, strict=True) if m]
            shown = ", ".join(samples[:3]) + (" ..." if len(samples) > 3 else "")
            details.append(f"{code} ({len(samples)}: {shown})")
    if details:
        extra = len(details) - _MAX_REPORTED
        text = "; ".join(details[:_MAX_REPORTED])
        if extra > 0:
            text += f"; and {extra} more variables"
        _warn(f"Missing input values give NA QPS for {text}.")


def _warn(message: str) -> None:
    warnings.warn(message, LipochartsWarning, stacklevel=4)
