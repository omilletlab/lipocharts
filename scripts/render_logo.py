"""Render the laboratory logo (SVG source) to the PNG used in the PDF report.

Usage (from the repository root):
    uv run --with resvg-py python scripts/render_logo.py

matplotlib can only place raster images, so the report uses a PNG rendered
from src/lipocharts/report/assets/lab-logo.svg at its native size
(2048 x 1433 px, over 1500 dpi at the printed size). resvg-py is only needed
to run this script; it is not a dependency of the package. System fonts are
not loaded (the SVG has no text elements), so the output is deterministic.
"""

from pathlib import Path

import resvg_py

ASSETS = Path("src/lipocharts/report/assets")


def main() -> None:
    png = resvg_py.svg_to_bytes(
        svg_path=str(ASSETS / "lab-logo.svg"), skip_system_fonts=True
    )
    target = ASSETS / "lab-logo.png"
    target.write_bytes(png)
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
