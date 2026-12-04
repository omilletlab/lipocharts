"""Quantile position score (QPS).

The QPS places a value within a reference distribution described by five
quantiles. This module reproduces the legacy R function
``labutils::compute_qps`` exactly, including its behaviour at the tails.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray

N_QUANTILES = 5


def quantile_position(
    x: ArrayLike,
    probs: ArrayLike,
    quants: ArrayLike,
) -> NDArray[np.float64]:
    """Compute the quantile position score of values given reference quantiles.

    Rules, applied in this order (legacy ``labutils::compute_qps``):

    1. A missing value (NaN) gives NaN.
    2. A value equal to one or more quantile values gives the mean of their
       probabilities.
    3. A value below the lowest quantile gives 0; above the highest gives 1.
       The score therefore jumps from 0 to the lowest probability (e.g. 0.025)
       at the lowest quantile, and from the highest probability to 1 at the
       highest quantile.
    4. Otherwise the score is interpolated linearly between the two quantiles
       that bracket the value.

    Parameters
    ----------
    x
        Values to score. Any shape that broadcasts with the leading dimensions
        of ``probs`` and ``quants``.
    probs
        Probabilities of the five reference quantiles, shape ``(..., 5)``,
        e.g. ``[0.025, 0.25, 0.5, 0.75, 0.975]``.
    quants
        Values of the five reference quantiles, shape ``(..., 5)``,
        non-decreasing along the last axis.

    Returns
    -------
    numpy.ndarray
        Scores between 0 and 1 (NaN where ``x`` is NaN), with the broadcast
        shape of the inputs.

    Raises
    ------
    ValueError
        If ``probs`` or ``quants`` do not have 5 values along the last axis,
        contain non-finite values, or ``quants`` decreases.

    Examples
    --------
    >>> quantile_position([40, 5, 95], [0, 0.25, 0.5, 0.75, 1], [10, 30, 50, 70, 90])
    array([0.375, 0.   , 1.   ])
    """
    x_arr = np.asarray(x, dtype=float)
    probs_arr = np.asarray(probs, dtype=float)
    quants_arr = np.asarray(quants, dtype=float)

    for name, arr in (("probs", probs_arr), ("quants", quants_arr)):
        if arr.ndim == 0 or arr.shape[-1] != N_QUANTILES:
            raise ValueError(
                f"{name} must have {N_QUANTILES} values along the last axis."
            )
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{name} must contain only finite values.")
    if np.any(np.diff(quants_arr, axis=-1) < 0):
        raise ValueError("quants must be non-decreasing along the last axis.")

    shape = np.broadcast_shapes(
        x_arr.shape, probs_arr.shape[:-1], quants_arr.shape[:-1]
    )
    xb = np.broadcast_to(x_arr, shape).reshape(-1)
    pb = np.broadcast_to(probs_arr, (*shape, N_QUANTILES)).reshape(-1, N_QUANTILES)
    qb = np.broadcast_to(quants_arr, (*shape, N_QUANTILES)).reshape(-1, N_QUANTILES)

    out = np.full(xb.shape, np.nan)
    valid = ~np.isnan(xb)

    # Rule 2: exact matches (NaN never compares equal, so missing values skip this).
    equal = qb == xb[:, np.newaxis]
    n_equal = equal.sum(axis=1)
    matched = n_equal > 0
    out[matched] = (
        np.where(equal[matched], pb[matched], 0.0).sum(axis=1) / n_equal[matched]
    )

    # Rule 3: truncation outside the extreme quantiles.
    rest = valid & ~matched
    below = rest & (xb < qb[:, 0])
    above = rest & (xb > qb[:, -1])
    out[below] = 0.0
    out[above] = 1.0

    # Rule 4: linear interpolation. The lower index matches R's findInterval():
    # the number of quantiles <= x, minus one (0-based).
    inside = rest & ~below & ~above
    if np.any(inside):
        xi, pi, qi = xb[inside], pb[inside], qb[inside]
        lower = (qi <= xi[:, np.newaxis]).sum(axis=1) - 1
        rows = np.arange(xi.size)
        x_low, x_high = qi[rows, lower], qi[rows, lower + 1]
        p_low, p_high = pi[rows, lower], pi[rows, lower + 1]
        # Same operation order as the legacy R code, for bit-identical results.
        out[inside] = p_low + ((xi - x_low) / (x_high - x_low)) * (p_high - p_low)

    return out.reshape(shape)
