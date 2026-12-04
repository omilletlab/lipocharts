"""Per-session state (``st.session_state``): nothing is shared between sessions.

Results and rendered files are kept in the session so that they are not
recomputed on every interaction. ``st.cache_data`` and ``st.cache_resource``
are not used: their caches are shared by all sessions of the server.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any, TypeVar

import pandas as pd
import streamlit as st

T = TypeVar("T")

_VERSION = "_version"
_MEMO = "_memo"


def key(name: str) -> str:
    """Widget key; `reset` changes them all, which clears every widget."""
    return f"{name}_{st.session_state.get(_VERSION, 0)}"


def reset() -> None:
    """Forget everything: uploads, inputs, results and rendered files."""
    version = st.session_state.get(_VERSION, 0)
    st.session_state.clear()
    st.session_state[_VERSION] = version + 1


def fingerprint(*parts: Any) -> str:
    """Hash identifying some inputs (to know when results are out of date)."""
    digest = hashlib.sha256()
    for part in parts:
        if isinstance(part, pd.DataFrame):
            part = part.to_csv(index=False)
        data = part if isinstance(part, bytes) else repr(part).encode("utf-8")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def memo(name: str, inputs: str, compute: Callable[[], T]) -> T:
    """Value of ``compute()``, reused while ``inputs`` (a fingerprint) is unchanged.

    One value per ``name``; errors are not stored (they are raised again).
    """
    store = st.session_state.setdefault(_MEMO, {})
    entry = store.get(name)
    if entry is not None and entry[0] == inputs:
        return entry[1]
    value = compute()
    store[name] = (inputs, value)
    return value


def get(name: str, default: Any = None) -> Any:
    """Value stored by `put`."""
    return st.session_state.get(f"_value_{name}", default)


def put(name: str, value: Any) -> None:
    """Store a value in the session (not tied to a widget)."""
    st.session_state[f"_value_{name}"] = value
