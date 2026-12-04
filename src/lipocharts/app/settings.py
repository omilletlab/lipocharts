"""Streamlit settings of the app, shared by the launcher and the tests."""

from __future__ import annotations

from collections.abc import Mapping

#: Maximum size of each uploaded file, in MB.
UPLOAD_LIMIT_MB = 20

#: Maximum number of samples in the ZIP of all reports. The ZIP is built in
#: memory, at about 1.3 s and 0.66 MB per sample (measured 2026-12-01): 100
#: samples take about 2 minutes and 66 MB. Larger batches could exhaust the
#: memory of a hosted app; ``lipocharts report`` writes them to disk instead.
ZIP_MAX_SAMPLES = 100

#: Blue of the laboratory logo: buttons, toggles, links and the app name.
PRIMARY_COLOR = "#356B9E"

#: App options: server, privacy and the theme (Streamlit's native theming; no
#: CSS is injected). They are also in ``.streamlit/config.toml`` at the
#: repository root, which is the only configuration Streamlit Community Cloud
#: reads (a test keeps both in sync). ``lipocharts gui`` passes them as
#: command-line flags, so they apply whatever the current directory. Only
#: scalar options are used: list-valued options do not pass as flags.
APP_OPTIONS: Mapping[str, object] = {
    "server.maxUploadSize": UPLOAD_LIMIT_MB,
    "browser.gatherUsageStats": False,
    "client.toolbarMode": "minimal",
    "theme.base": "light",
    "theme.primaryColor": PRIMARY_COLOR,
    "theme.linkColor": "#2A5077",
    "theme.textColor": "#1F2933",
    "theme.backgroundColor": "#FFFFFF",
    "theme.secondaryBackgroundColor": "#F1F5F9",
    "theme.borderColor": "#CBD5E1",
    "theme.showWidgetBorder": True,
    "theme.font": "sans-serif",
    "theme.baseFontSize": 17,
    "theme.baseRadius": "0.5rem",
}

#: Options for local runs only: listen on this computer, not on the network.
LOCAL_OPTIONS: Mapping[str, object] = {"server.address": "localhost"}

#: Width of the page content, in pixels (narrower on small screens).
CONTENT_WIDTH = 1100


def command_line_flags(options: Mapping[str, object]) -> list[str]:
    """Options as ``streamlit run`` flags (``--section.option=value``)."""
    return [f"--{name}={_text(value)}" for name, value in options.items()]


def _text(value: object) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)
