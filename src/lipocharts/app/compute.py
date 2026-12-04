"""Calls to the lipocharts API from the app.

Streamlit runs each session in a thread of the same process. Capturing
warnings (``warnings.catch_warnings``) and drawing with matplotlib change
process-wide state, so every call goes through one lock: sessions take turns,
and each one gets only its own warnings.
"""

from __future__ import annotations

import io
import threading
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, ParamSpec, TypeVar

from matplotlib.figure import Figure

from lipocharts.exceptions import LipochartsWarning

P = ParamSpec("P")
T = TypeVar("T")

_LOCK = threading.Lock()

#: Resolution of the figures shown on screen.
SCREEN_DPI = 150


@dataclass(frozen=True, slots=True)
class Outcome(Generic[T]):
    """Result of an API call and the lipocharts warnings it gave."""

    value: T
    warnings: tuple[str, ...]


def call(function: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> Outcome[T]:
    """Call ``function``, collecting its `LipochartsWarning` messages.

    Exceptions are not caught: the app shows them (see `ui.show_error`).
    """
    with _LOCK, warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", LipochartsWarning)
        value = function(*args, **kwargs)
    messages = tuple(
        str(w.message) for w in caught if issubclass(w.category, LipochartsWarning)
    )
    return Outcome(value, messages)


def png(build: Callable[P, Figure], *args: P.args, **kwargs: P.kwargs) -> bytes:
    """Build a figure with ``build(*args, **kwargs)`` and return it as PNG."""

    def render() -> bytes:
        buffer = io.BytesIO()
        build(*args, **kwargs).savefig(buffer, format="png", dpi=SCREEN_DPI)
        return buffer.getvalue()

    return call(render).value
