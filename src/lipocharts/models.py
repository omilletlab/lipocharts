"""Reference models: age- and sex-specific quantile tables.

A reference model is a table with, for every variable, sex and integer age,
five reference quantile values (``q1..q5``) and their probabilities
(``p1..p5``). Models are packaged under ``lipocharts/data/models/<model_id>/``
as ``quantiles.csv`` plus ``manifest.json`` (see the documentation on the
reference table export).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from lipocharts.covariates import normalize_sex, resolve_age
from lipocharts.qps import N_QUANTILES, quantile_position

#: Model used when no model id is given.
DEFAULT_MODEL_ID = "general_population_20_90_20250717"

#: Manifest schema version understood by this package.
SCHEMA_VERSION = 1

SEXES: tuple[str, str] = ("female", "male")

_PROB_COLUMNS = tuple(f"p{k}" for k in range(1, N_QUANTILES + 1))
_VALUE_COLUMNS = tuple(f"q{k}" for k in range(1, N_QUANTILES + 1))
_TABLE_COLUMNS = ("variable", "sex", "age", *_PROB_COLUMNS, *_VALUE_COLUMNS)


def _decode(
    flat: int, variables: Sequence[str], n_ages: int, age_min: int
) -> tuple[str, str, int]:
    cell, a = divmod(flat, n_ages)
    v, s = divmod(cell, len(SEXES))
    return variables[v], SEXES[s], age_min + a


def _models_root() -> Traversable:
    return files("lipocharts") / "data" / "models"


@dataclass(frozen=True, slots=True, eq=False)
class ReferenceModel:
    """Age- and sex-specific reference quantiles for a set of variables.

    Instances are immutable. Use `load_model` to get a packaged model.

    Attributes
    ----------
    model_id
        Model identifier.
    variables
        Canonical variable names, sorted.
    age_min, age_max
        Age range covered (integer ages, inclusive).
    probs
        Quantile probabilities, shape ``(n_variables, 2, n_ages, 5)``; the
        second axis is sex in the order of `SEXES`.
    quants
        Quantile values, same shape as ``probs``.
    manifest
        Read-only metadata from ``manifest.json`` (empty for models built in
        memory).
    """

    model_id: str
    variables: tuple[str, ...] = field(repr=False)
    age_min: int
    age_max: int
    probs: NDArray[np.float64] = field(repr=False)
    quants: NDArray[np.float64] = field(repr=False)
    manifest: Mapping[str, Any] = field(default_factory=dict, repr=False)
    _index: Mapping[str, int] = field(init=False, repr=False)
    _casefold: Mapping[str, str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        """Check the array shapes and build the variable lookups."""
        n_ages = self.age_max - self.age_min + 1
        expected = (len(self.variables), len(SEXES), n_ages, N_QUANTILES)
        for name in ("probs", "quants"):
            array = np.array(getattr(self, name), dtype=float)
            if array.shape != expected:
                raise ValueError(
                    f"{name} must have shape {expected}, got {array.shape}."
                )
            if not np.all(np.isfinite(array)):
                raise ValueError(f"{name} must contain only finite values.")
            if np.any(np.diff(array, axis=-1) < 0):
                raise ValueError(f"{name} must be non-decreasing across quantiles.")
            array.flags.writeable = False
            object.__setattr__(self, name, array)

        if len(set(self.variables)) != len(self.variables):
            raise ValueError("Variable names must be unique.")
        casefold: dict[str, str] = {}
        for name in self.variables:
            key = name.casefold()
            if key in casefold:
                raise ValueError(
                    f"Variables {casefold[key]!r} and {name!r} differ only in case."
                )
            casefold[key] = name

        object.__setattr__(self, "manifest", MappingProxyType(dict(self.manifest)))
        object.__setattr__(
            self,
            "_index",
            MappingProxyType({name: i for i, name in enumerate(self.variables)}),
        )
        object.__setattr__(self, "_casefold", MappingProxyType(casefold))

    @classmethod
    def from_rows(
        cls,
        model_id: str,
        rows: Iterable[Mapping[str, Any]],
        manifest: Mapping[str, Any] | None = None,
    ) -> ReferenceModel:
        """Build a model from table rows.

        Parameters
        ----------
        model_id
            Model identifier.
        rows
            One mapping per variable, sex and integer age, with keys
            ``variable``, ``sex``, ``age``, ``p1..p5`` and ``q1..q5``. The
            rows must form a complete grid: every variable for both sexes and
            every age between the minimum and maximum age.
        manifest
            Optional metadata.

        Returns
        -------
        ReferenceModel

        Raises
        ------
        ValueError
            If rows are duplicated, the grid is incomplete, or values are
            invalid.
        """
        records = [[row[column] for column in _TABLE_COLUMNS] for row in rows]
        return cls._from_records(model_id, records, manifest)

    @classmethod
    def _from_records(
        cls,
        model_id: str,
        records: Sequence[Sequence[Any]],
        manifest: Mapping[str, Any] | None,
    ) -> ReferenceModel:
        # records: lists ordered as _TABLE_COLUMNS (values may be strings).
        if not records:
            raise ValueError("The model table is empty.")
        names = [str(record[0]) for record in records]
        sexes = [str(record[1]) for record in records]
        unknown = sorted(set(sexes) - set(SEXES))
        if unknown:
            raise ValueError(f"Unknown sex value(s) in model table: {unknown}.")
        ages = np.array([int(record[2]) for record in records], dtype=np.int64)
        numbers = np.array([record[3:] for record in records], dtype=float)

        variables = tuple(sorted(set(names)))
        var_index = {name: i for i, name in enumerate(variables)}
        age_min, age_max = int(ages.min()), int(ages.max())
        n_ages = age_max - age_min + 1
        v = np.array([var_index[name] for name in names], dtype=np.intp)
        s = np.array([SEXES.index(sex) for sex in sexes], dtype=np.intp)
        flat = (v * len(SEXES) + s) * n_ages + (ages - age_min)

        unique_flat, counts = np.unique(flat, return_counts=True)
        if np.any(counts > 1):
            dup = int(unique_flat[np.argmax(counts > 1)])
            raise ValueError(
                f"Duplicated model row: {_decode(dup, variables, n_ages, age_min)}."
            )
        n_cells = len(variables) * len(SEXES) * n_ages
        if unique_flat.size != n_cells:
            missing = np.setdiff1d(np.arange(n_cells), unique_flat)
            shown = ", ".join(
                str(_decode(int(i), variables, n_ages, age_min)) for i in missing[:5]
            )
            raise ValueError(
                f"Incomplete model table: {missing.size} missing rows, e.g. {shown}."
            )

        shape = (len(variables), len(SEXES), n_ages, N_QUANTILES)
        probs = np.empty(shape)
        quants = np.empty(shape)
        probs.reshape(-1, N_QUANTILES)[flat] = numbers[:, :N_QUANTILES]
        quants.reshape(-1, N_QUANTILES)[flat] = numbers[:, N_QUANTILES:]
        return cls(
            model_id=model_id,
            variables=variables,
            age_min=age_min,
            age_max=age_max,
            probs=probs,
            quants=quants,
            manifest=manifest or {},
        )

    def canonical_variable(self, name: str) -> str | None:
        """Return the model's name for a variable, ignoring letter case.

        For example ``"ldch"`` and ``"LDCH"`` both give ``"LDCH"``. Returns
        None if the model has no table for the variable.
        """
        return self._casefold.get(name.casefold())

    def table(
        self, variable: str, sex: str, age: int
    ) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """Return ``(probs, quants)`` for one variable, sex and integer age.

        ``variable`` is matched ignoring case; ``sex`` accepts the same values
        as `lipocharts.covariates.normalize_sex`. ``age`` must be an integer
        within the model's range (no truncation or clamping is applied).
        """
        v = self._variable_index(variable)
        s = SEXES.index(str(normalize_sex([sex])[0]))
        if not isinstance(age, int | np.integer) or not (
            self.age_min <= age <= self.age_max
        ):
            raise ValueError(
                f"age must be an integer between {self.age_min} and {self.age_max}."
            )
        a = int(age) - self.age_min
        return self.probs[v, s, a], self.quants[v, s, a]

    def qps(
        self,
        variable: str,
        values: ArrayLike,
        ages: ArrayLike,
        sexes: ArrayLike,
        ids: Sequence[Any] | None = None,
    ) -> NDArray[np.float64]:
        """Quantile position scores of one variable for several samples.

        Reproduces ``labutils::compute_model_qps`` for a single variable:
        ages are truncated and limited to the model's range (see
        `lipocharts.covariates.resolve_age`), and each value is scored with
        `lipocharts.qps.quantile_position` against the table for its sex and
        age.

        Parameters
        ----------
        variable
            Variable name, matched ignoring case.
        values
            Values to score, one per sample (NaN allowed: gives NaN).
        ages, sexes
            One per sample, or a single value applied to all samples.
        ids
            Sample identifiers used in error messages.

        Returns
        -------
        numpy.ndarray
            One score per sample.

        Raises
        ------
        KeyError
            If the model has no table for ``variable``.
        ValueError
            If an age or sex is missing or invalid.
        """
        self._variable_index(variable)  # fail early on unknown variables
        values_arr = np.asarray(values, dtype=float).reshape(-1)
        n = values_arr.size
        age_resolution = resolve_age(
            _broadcast(ages, n, "ages"), self.age_min, self.age_max, ids
        )
        sex_codes = normalize_sex(_broadcast(sexes, n, "sexes"), ids)
        return self._qps_resolved(
            variable, values_arr, age_resolution.age_used, sex_codes
        )

    def _qps_resolved(
        self,
        variable: str,
        values: NDArray[np.float64],
        age_used: NDArray[np.int64],
        sex_codes: NDArray[np.str_],
    ) -> NDArray[np.float64]:
        # Scores with ages and sexes already validated and resolved
        # (age_used within range, sex_codes "female"/"male").
        v = self._variable_index(variable)
        s = (sex_codes == SEXES[1]).astype(np.intp)
        a = age_used - self.age_min
        return quantile_position(values, self.probs[v, s, a], self.quants[v, s, a])

    def _variable_index(self, variable: str) -> int:
        canonical = self.canonical_variable(variable)
        if canonical is None:
            raise KeyError(
                f"Model {self.model_id!r} has no reference table for {variable!r}."
            )
        return self._index[canonical]


def _broadcast(values: ArrayLike, n: int, name: str) -> NDArray[np.object_]:
    array = np.asarray([values] if isinstance(values, str) else values, dtype=object)
    if array.ndim == 0:
        return np.full(n, array.item(), dtype=object)
    array = array.reshape(-1)
    if array.size == 1:
        return np.full(n, array[0], dtype=object)
    if array.size != n:
        raise ValueError(f"Expected 1 or {n} {name}, got {array.size}.")
    return array


def list_models() -> tuple[str, ...]:
    """Return the identifiers of the packaged reference models, sorted.

    Returns
    -------
    tuple of str
        Model identifiers, for `load_model` or the ``model`` argument of
        `lipocharts.score`.

    Examples
    --------
    >>> DEFAULT_MODEL_ID in list_models()
    True
    """
    return tuple(
        sorted(
            entry.name
            for entry in _models_root().iterdir()
            if entry.is_dir() and (entry / "manifest.json").is_file()
        )
    )


def load_model(model_id: str = DEFAULT_MODEL_ID) -> ReferenceModel:
    """Load a packaged reference model.

    The model is read once and cached; later calls return the same object.
    The table checksum is verified against the manifest.

    Parameters
    ----------
    model_id
        Identifier of the model (see `list_models`).

    Returns
    -------
    ReferenceModel

    Raises
    ------
    ValueError
        If the model does not exist, or its files are corrupted or
        inconsistent with the manifest.

    Examples
    --------
    >>> model = load_model()
    >>> model.model_id, model.age_min, model.age_max, len(model.variables)
    ('general_population_20_90_20250717', 20, 90, 113)
    """
    available = list_models()
    if model_id not in available:
        raise ValueError(
            f"Unknown model {model_id!r}. Available: {', '.join(available)}."
        )
    return _load_packaged(model_id)


@cache
def _load_packaged(model_id: str) -> ReferenceModel:
    # Cached by model id, so load_model() and load_model(DEFAULT_MODEL_ID)
    # return the same object.
    return _load_model_dir(_models_root() / model_id, model_id)


def _load_model_dir(directory: Traversable, model_id: str) -> ReferenceModel:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"Model {model_id!r} has manifest schema version "
            f"{manifest.get('schema_version')!r}; expected {SCHEMA_VERSION}."
        )
    if manifest.get("model_id") != model_id:
        raise ValueError(
            f"Manifest model_id {manifest.get('model_id')!r} does not match "
            f"directory {model_id!r}."
        )

    content = (directory / "quantiles.csv").read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    if checksum != manifest["files"]["quantiles.csv"]:
        raise ValueError(
            f"Checksum mismatch for model {model_id!r}: quantiles.csv is "
            "corrupted or was modified without updating manifest.json."
        )

    header, *records = csv.reader(io.StringIO(content.decode("utf-8")))
    if tuple(header) != _TABLE_COLUMNS:
        raise ValueError(f"Model {model_id!r}: unexpected columns {header}.")
    if len(records) != manifest["n_rows"]:
        raise ValueError(
            f"Model {model_id!r}: expected {manifest['n_rows']} rows, "
            f"got {len(records)}."
        )
    model = ReferenceModel._from_records(model_id, records, manifest)
    if [model.age_min, model.age_max] != manifest["age_range"]:
        raise ValueError(f"Model {model_id!r}: age range does not match manifest.")
    if len(model.variables) != manifest["n_variables"]:
        raise ValueError(f"Model {model_id!r}: variable count does not match manifest.")
    return model
