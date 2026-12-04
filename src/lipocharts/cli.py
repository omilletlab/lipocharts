"""Command-line interface: ``lipocharts score | report | models | examples``."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import warnings
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from lipocharts import __version__
from lipocharts.bruker import read_lipoprotein_reports
from lipocharts.exceptions import LipochartsWarning, MetscoreInputError
from lipocharts.inputs import SAMPLE_ID, merge_metadata, read_bruker_files
from lipocharts.io import TABLE_SUFFIXES, csv_bytes, read_table, write_table
from lipocharts.models import DEFAULT_MODEL_ID, list_models, load_model
from lipocharts.report import prepare_report_samples, write_reports
from lipocharts.resources import (
    EXAMPLE_BRUKER_FILES,
    EXAMPLE_DATA_CSV,
    EXAMPLE_METADATA_CSV,
    example_metadata,
)
from lipocharts.tabular import score

PROG = "lipocharts"
DEFAULT_OUTPUT = Path("lipocharts_scores.csv")
DEFAULT_EXAMPLES_DIR = Path("lipocharts-examples")
DEFAULT_REPORTS_DIR = Path("lipocharts_reports")
#: Added to MetSCORE input errors (`MetscoreInputError`) raised by the API.
METSCORE_HINT = (
    "Add the metabolite values (or the Bruker metabolite reports), or use "
    "--no-metscore to make the reports without MetSCORE."
)

_DESCRIPTION = (
    "Quantile positions (0-1) of NMR lipoprotein values in an age- and "
    "sex-specific reference population. Not a cardiovascular risk estimate."
)


class CliError(Exception):
    """An error reported to the user with exit status 2."""


def _date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"invalid date {text!r} (use YYYY-MM-DD)"
        ) from exc


def _add_input_options(parser: argparse.ArgumentParser) -> None:
    """Options shared by 'score' and 'report': inputs, covariates, model."""
    parser.add_argument(
        "--overwrite", action="store_true", help="replace existing output files"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat warnings (NA results) as errors; no output is written",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_ID,
        help="reference model id (see 'lipocharts models')",
    )

    table = parser.add_argument_group("table input")
    table.add_argument("--id-column", help="column with sample identifiers")
    table.add_argument("--age-column", default="age", help="age column (default: age)")
    table.add_argument("--sex-column", default="sex", help="sex column (default: sex)")

    bruker = parser.add_argument_group(
        "Bruker XML input (age and sex are not in the XML files)"
    )
    bruker.add_argument("--age", type=float, help="age in years (only with one sample)")
    bruker.add_argument("--sex", help="male, female, M or F (only with one sample)")
    bruker.add_argument(
        "--metadata",
        type=Path,
        help="CSV/XLSX with columns sample_id, age and sex, one row per sample",
    )

    assumed = parser.add_argument_group(
        "assumed values (recorded as assumed in the output)"
    )
    assumed.add_argument(
        "--assume-age", type=float, help="age to assume for all samples without one"
    )
    assumed.add_argument(
        "--assume-sex", help="sex to assume for all samples without one"
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser."""
    parser = argparse.ArgumentParser(prog=PROG, description=_DESCRIPTION)
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    score_parser = commands.add_parser(
        "score",
        help="compute quantile position scores (QPS)",
        description=(
            "Compute QPS for one CSV/XLSX table (one row per sample, with age "
            "and sex columns) or for one or more Bruker lipo_results.xml files."
        ),
    )
    score_parser.add_argument(
        "inputs",
        nargs="+",
        type=Path,
        help="one .csv/.xlsx table, or one or more Bruker lipoprotein .xml files",
    )
    score_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"output .csv or .xlsx (default: {DEFAULT_OUTPUT})",
    )
    _add_input_options(score_parser)

    report_parser = commands.add_parser(
        "report",
        help="write per-sample reports (PDF and QPS profile)",
        description=(
            "Write one A4 PDF report and one QPS profile (PNG and SVG) per "
            "sample. Needs all 113 phase-1 variables and, unless --no-metscore, "
            "the MetSCORE inputs: metabolite columns in a table, or the Bruker "
            "metabolite report (plasma_quant_report.xml) of each sample."
        ),
    )
    report_parser.add_argument(
        "inputs",
        nargs="+",
        type=Path,
        help=(
            "one .csv/.xlsx table, or Bruker .xml files (lipoprotein and "
            "metabolite reports, in any order)"
        ),
    )
    report_parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=DEFAULT_REPORTS_DIR,
        help=f"output directory (default: {DEFAULT_REPORTS_DIR})",
    )
    report_parser.add_argument(
        "--no-metscore",
        action="store_true",
        help='make the reports without MetSCORE ("MetSCORE not computed")',
    )
    report_parser.add_argument(
        "--no-logo",
        action="store_true",
        help="leave out the laboratory and CIC bioGUNE logos",
    )
    report_parser.add_argument(
        "--report-date", type=_date, help="date shown in the report (default: today)"
    )
    _add_input_options(report_parser)

    commands.add_parser("models", help="list the packaged reference models")

    commands.add_parser(
        "gui",
        help="open the graphical interface in the browser (needs the 'app' extra)",
        description=(
            "Start the Streamlit app on this computer (only reachable from it) "
            "and open it in the browser. Stop it with Ctrl+C."
        ),
    )

    examples = commands.add_parser("examples", help="export the example files")
    examples.add_argument(
        "destination",
        nargs="?",
        type=Path,
        default=DEFAULT_EXAMPLES_DIR,
        help=f"destination directory (default: {DEFAULT_EXAMPLES_DIR})",
    )
    examples.add_argument(
        "--overwrite", action="store_true", help="replace existing example files"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface. Returns the exit status."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "score":
            return _score(args)
        if args.command == "report":
            return _report(args)
        if args.command == "models":
            return _models()
        if args.command == "gui":
            from lipocharts.app.launcher import run  # imports Streamlit lazily

            return run()
        return _examples(args.destination, overwrite=args.overwrite)
    except MetscoreInputError as exc:
        parser.exit(status=2, message=f"{PROG}: error: {exc} {METSCORE_HINT}\n")
    except (
        CliError,
        FileNotFoundError,
        FileExistsError,
        ImportError,
        ValueError,
    ) as exc:
        parser.exit(status=2, message=f"{PROG}: error: {exc}\n")
    return 0  # unreachable; parser.exit raises SystemExit


# ---- score -----------------------------------------------------------------


def _score(args: argparse.Namespace) -> int:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", LipochartsWarning)
        if _is_bruker(args.inputs):
            data = _with_covariates(args, read_lipoprotein_reports(args.inputs))
            id_column, age_column, sex_column = SAMPLE_ID, "age", "sex"
        else:
            data, id_column = _table_input(args)
            age_column, sex_column = args.age_column, args.sex_column
        result = score(
            data,
            id_column=id_column,
            age_column=age_column,
            sex_column=sex_column,
            assume_age=args.assume_age,
            assume_sex=args.assume_sex,
            model=args.model,
            include_model_id=True,
        )

    _report_warnings(caught, strict=args.strict)
    try:
        written = write_table(result, args.output, overwrite=args.overwrite)
    except FileExistsError as exc:
        raise CliError(f"{exc} Use --overwrite to replace it.") from exc
    print(written)
    return 0


def _report_warnings(caught: list[warnings.WarningMessage], *, strict: bool) -> None:
    """Print lipocharts warnings to stderr; with strict, fail instead."""
    ours = [w for w in caught if issubclass(w.category, LipochartsWarning)]
    for warning in ours:
        print(f"{PROG}: warning: {warning.message}", file=sys.stderr)
    for warning in caught:
        if not issubclass(warning.category, LipochartsWarning):
            warnings.warn_explicit(
                warning.message, warning.category, warning.filename, warning.lineno
            )
    if strict and ours:
        raise CliError(f"{len(ours)} warning(s) with --strict; no output written.")


# ---- report ----------------------------------------------------------------


def _report(args: argparse.Namespace) -> int:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", LipochartsWarning)
        if _is_bruker(args.inputs):
            _check_bruker_options(args)
            bruker = read_bruker_files(args.inputs, metscore=not args.no_metscore)
            data = _with_covariates(args, bruker.data)
            id_column, age_column, sex_column = SAMPLE_ID, "age", "sex"
            metscore = bruker.metscore_for_report()
        else:
            data, id_column = _table_input(args)
            age_column, sex_column = args.age_column, args.sex_column
            metscore = not args.no_metscore
        samples = prepare_report_samples(
            data,
            id_column=id_column,
            age_column=age_column,
            sex_column=sex_column,
            assume_age=args.assume_age,
            assume_sex=args.assume_sex,
            metscore=metscore,
            model=args.model,
        )
    _report_warnings(caught, strict=args.strict)
    try:
        written = write_reports(
            samples,
            args.output_dir,
            report_date=args.report_date,
            logos=not args.no_logo,
            overwrite=args.overwrite,
        )
    except FileExistsError as exc:
        raise CliError(f"{exc} Use --overwrite to replace them.") from exc
    for files in written:
        print(files.pdf)
    return 0


# ---- inputs ----------------------------------------------------------------


def _is_bruker(inputs: list[Path]) -> bool:
    suffixes = {path.suffix.lower() for path in inputs}
    if suffixes == {".xml"}:
        return True
    if len(inputs) == 1 and suffixes <= set(TABLE_SUFFIXES):
        return False
    raise CliError(
        "Expected one .csv/.xlsx table, or one or more Bruker .xml files "
        f"(got: {', '.join(str(p) for p in inputs)})."
    )


def _table_input(args: argparse.Namespace) -> tuple[pd.DataFrame, str | None]:
    used = [
        name
        for name, value in (
            ("--age", args.age),
            ("--sex", args.sex),
            ("--metadata", args.metadata),
        )
        if value is not None
    ]
    if used:
        verb = "applies" if len(used) == 1 else "apply"
        raise CliError(
            f"{', '.join(used)} {verb} only to Bruker XML input; a table needs "
            "age and sex columns (or --assume-age/--assume-sex)."
        )
    return read_table(args.inputs[0]), args.id_column


def _check_bruker_options(args: argparse.Namespace) -> None:
    """Options that do not apply to Bruker input (checked before reading)."""
    if args.id_column is not None:
        raise CliError("--id-column only applies to table input.")
    if args.metadata is not None and (args.age is not None or args.sex is not None):
        raise CliError("Use either --metadata or --age/--sex, not both.")


def _with_covariates(args: argparse.Namespace, data: pd.DataFrame) -> pd.DataFrame:
    """Add age and sex to a table read from Bruker reports."""
    _check_bruker_options(args)
    if (args.age is not None or args.sex is not None) and len(data) > 1:
        raise CliError(
            "--age and --sex apply to a single sample; for several samples use "
            "--metadata (columns sample_id, age, sex)."
        )
    if args.metadata is not None:
        data = merge_metadata(
            data, read_table(args.metadata), source=str(args.metadata)
        )
    if args.age is not None:
        data["age"] = args.age
    if args.sex is not None:
        data["sex"] = args.sex

    if "age" not in data.columns and args.assume_age is None:
        raise CliError(
            "Bruker reports do not contain age: use --age (one file), "
            "--metadata, or an explicit --assume-age."
        )
    if "sex" not in data.columns and args.assume_sex is None:
        raise CliError(
            "Bruker reports do not contain sex: use --sex (one file), "
            "--metadata, or an explicit --assume-sex."
        )
    return data


# ---- models and examples ---------------------------------------------------


def _models() -> int:
    for model_id in list_models():
        model = load_model(model_id)
        default = " (default)" if model_id == DEFAULT_MODEL_ID else ""
        print(f"{model_id}{default}")
        print(
            f"  ages {model.age_min}-{model.age_max}, {len(model.variables)} variables"
        )
        description = model.manifest.get("description")
        if description:
            print(f"  {description}")
    return 0


def _examples(destination: Path, *, overwrite: bool) -> int:
    files = {Path("example_data.csv"): EXAMPLE_DATA_CSV.read_bytes()}
    files.update(
        {Path("bruker") / f.name: f.read_bytes() for f in EXAMPLE_BRUKER_FILES}
    )
    # Age and sex of the Bruker samples (not in the reports), for --metadata.
    files[Path("bruker") / EXAMPLE_METADATA_CSV] = csv_bytes(example_metadata())
    existing = [
        str(destination / name) for name in files if (destination / name).exists()
    ]
    if existing and not overwrite:
        raise CliError(
            f"Example files already exist: {', '.join(existing)} (use --overwrite)."
        )
    for name, contents in files.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
