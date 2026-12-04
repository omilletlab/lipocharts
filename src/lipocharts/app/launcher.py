"""``lipocharts gui``: start the Streamlit app on this computer."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from lipocharts.app.settings import APP_OPTIONS, LOCAL_OPTIONS, command_line_flags

APP_FILE = Path(__file__).with_name("streamlit_app.py")


def command() -> list[str]:
    """The ``streamlit run`` command, with the app settings as flags."""
    options = {**APP_OPTIONS, **LOCAL_OPTIONS}
    return [
        sys.executable, "-m", "streamlit", "run", str(APP_FILE),
        *command_line_flags(options),
    ]  # fmt: skip


def run() -> int:
    """Run the app until it is stopped (Ctrl+C). Returns the exit status.

    Raises
    ------
    ImportError
        If Streamlit is not installed (the ``app`` extra).
    """
    if importlib.util.find_spec("streamlit") is None:
        raise ImportError(
            "The GUI needs the 'app' extra (Streamlit): install lipocharts "
            "with the 'app' extra, e.g. uv pip install 'lipocharts[app]'."
        )
    try:
        return subprocess.run(command(), check=False).returncode
    except KeyboardInterrupt:  # Ctrl+C also stops Streamlit itself
        return 0
