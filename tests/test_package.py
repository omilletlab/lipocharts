"""Smoke tests for the package skeleton."""

import lipocharts


def test_version_is_exposed() -> None:
    assert isinstance(lipocharts.__version__, str)
    assert lipocharts.__version__


def test_visible_name_in_readme_and_docs() -> None:
    """The visible name comes from one constant; the docs must match it."""
    from pathlib import Path

    from lipocharts.report import APP_NAME

    root = Path(__file__).resolve().parents[1]
    for page in ("README.md", "docs/index.md"):
        assert (root / page).read_text(encoding="utf-8").startswith(f"# {APP_NAME}\n")
    mkdocs = (root / "mkdocs.yml").read_text(encoding="utf-8")
    assert mkdocs.startswith(f"site_name: {APP_NAME}\n")


def test_public_api_is_in_the_api_reference() -> None:
    """Every public name appears in docs/api.md under its import path."""
    import re
    from pathlib import Path

    import lipocharts.report

    root = Path(__file__).resolve().parents[1]
    page = (root / "docs" / "api.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"`(lipocharts(?:\.report)?\.\w+)`", page))
    documented |= set(re.findall(r"^::: (lipocharts(?:\.report)?\.\w+)$", page, re.M))
    public = [f"lipocharts.{name}" for name in lipocharts.__all__]
    public += [f"lipocharts.report.{name}" for name in lipocharts.report.__all__]
    assert [name for name in public if name not in documented] == []
