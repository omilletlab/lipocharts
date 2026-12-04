"""De-identify real Bruker XML report pairs for use as packaged examples.

Usage::

    uv run python scripts/anonymize_bruker_examples.py SOURCE_DIR OUTPUT_DIR

SOURCE_DIR holds ``sample_NNN_lipoproteins.xml`` and
``sample_NNN_metabolites.xml`` files (the original reports, renamed). For each
file, only these metadata are changed; every other byte is kept, so the
measured values are untouched:

- ``SAMPLE@name``: the original sample identifier, replaced by ``sample_NNN``
  (taken from the file name);
- ``SAMPLE@date``: the acquisition date, replaced by a fixed placeholder;
- ``SAMPLE@project``: the project name, replaced by a fixed label;
- ``RESULTS@version``: the build timestamp after the version number is
  removed (``"Version 1.0.0, <date time>"`` becomes ``"Version 1.0.0"``).

Kept: ``SAMPLE@type`` (sample matrix), ``QUANTIFICATION@version`` and the
software name in ``RESULTS@version`` (the reader uses them to detect the report
type), and every ``PARAMETER`` element with its values, limits and reference
ranges.

After writing, the script checks that (1) the XML trees are identical except
for the attributes above, (2) the values read by lipocharts and metscore are
identical, and (3) no text of the removed metadata (whole values or their
alphanumeric tokens of 3+ characters) appears in the cleaned files. It prints
only field names and counts, never the original values.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from metscore.bruker import read_bruker_report

PLACEHOLDER_DATE = "01-Jan-2000 00:00:00"
PROJECT_LABEL = "lipocharts example (de-identified)"
FILE_NAME = re.compile(r"(sample_\d{3})_(lipoproteins|metabolites)\.xml")
VERSION_TIMESTAMP = re.compile(r"^(Version [\d.]+),\s*\S+\s+\S+$")
CLEANED = ("SAMPLE@name", "SAMPLE@date", "SAMPLE@project", "RESULTS@version")


def _replace_attribute(text: str, tag: str, attribute: str, value: str) -> str:
    """Replace one attribute of the single ``tag`` element, keeping all else."""
    pattern = re.compile(rf'(<{tag}\b[^>]*?\s{attribute}=")([^"]*)(")')
    if len(pattern.findall(text)) != 1:
        raise ValueError(f"expected one {tag}@{attribute}")
    return pattern.sub(lambda m: m.group(1) + value + m.group(3), text)


def _clean_version(version: str) -> str:
    match = VERSION_TIMESTAMP.match(version)
    return match.group(1) if match else version


def anonymize(text: str, sample_id: str) -> str:
    """Return the report text with the identifying metadata replaced."""
    root = ET.fromstring(text.encode("utf-8"))
    text = _replace_attribute(text, "SAMPLE", "name", sample_id)
    text = _replace_attribute(text, "SAMPLE", "date", PLACEHOLDER_DATE)
    text = _replace_attribute(text, "SAMPLE", "project", PROJECT_LABEL)
    version = root.get("version", "")
    return _replace_attribute(text, "RESULTS", "version", _clean_version(version))


def _removed_texts(original: str) -> set[str]:
    """Metadata texts that must not survive: whole values and their tokens."""
    root = ET.fromstring(original.encode("utf-8"))
    sample = root.find("SAMPLE")
    values = [sample.get(a, "") for a in ("name", "date", "project")]
    version = root.get("version", "")
    values.append(version[len(_clean_version(version)) :])
    texts = {v.strip() for v in values if v.strip()}
    for value in list(texts):
        texts.update(t for t in re.findall(r"[A-Za-z0-9]+", value) if len(t) >= 3)
    return texts


def _tree_without_cleaned(text: str) -> list[tuple]:
    root = ET.fromstring(text.encode("utf-8"))
    rows = []
    for element in root.iter():
        attributes = {
            k: v
            for k, v in element.attrib.items()
            if f"{element.tag}@{k}" not in CLEANED
        }
        rows.append((element.tag, sorted(attributes.items()), element.text))
    return rows


def _values(path: Path) -> dict[str, float]:
    report = read_bruker_report(path)
    return {n: float(p.value) for n, p in report.parameters.items()}


def _same_values(a: dict[str, float], b: dict[str, float]) -> bool:
    return a.keys() == b.keys() and all(
        a[k] == b[k] or (math.isnan(a[k]) and math.isnan(b[k])) for k in a
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)

    sources = sorted(
        p for p in args.source.glob("*.xml") if FILE_NAME.fullmatch(p.name)
    )
    if not sources:
        print(f"No sample_NNN_*.xml files in {args.source}", file=sys.stderr)
        return 1
    args.output.mkdir(parents=True, exist_ok=True)

    removed: set[str] = set()
    problems = []
    for source in sources:
        sample_id = FILE_NAME.fullmatch(source.name).group(1)
        original = source.read_text(encoding="utf-8")
        cleaned = anonymize(original, sample_id)
        target = args.output / source.name
        target.write_text(cleaned, encoding="utf-8", newline="")
        removed |= _removed_texts(original)
        if _tree_without_cleaned(original) != _tree_without_cleaned(cleaned):
            problems.append(f"{source.name}: XML differs outside the cleaned fields")
        if not _same_values(_values(source), _values(target)):
            problems.append(f"{source.name}: values read differ")

    # A removed token may legitimately occur in kept content (e.g. a year in a
    # software version); report counts so they can be reviewed.
    outputs = [args.output / s.name for s in sources]
    leaks = 0
    for path in outputs:
        text = path.read_text(encoding="utf-8")
        leaks += sum(1 for t in removed if t in text)
    print(f"Files written: {len(outputs)} to {args.output}")
    print(f"Fields cleaned: {', '.join(CLEANED)}")
    print(f"Removed metadata texts checked: {len(removed)}; found in output: {leaks}")
    for problem in problems:
        print(f"PROBLEM: {problem}")
    return 1 if problems or leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())
