"""Build the packaged examples from de-identified Bruker report pairs.

Usage::

    uv run python scripts/anonymize_bruker_examples.py RAW_DIR CLEAN_DIR
    uv run python scripts/build_examples.py CLEAN_DIR COVARIATES_CSV

CLEAN_DIR holds the de-identified ``sample_NNN_lipoproteins.xml`` and
``sample_NNN_metabolites.xml`` pairs (output of
``anonymize_bruker_examples.py``; keep it outside the repository).
COVARIATES_CSV gives ``sample_id``, ``sex`` and ``age`` of every sample; only
those three columns are read.

Writes to ``src/lipocharts/data/examples/`` (or ``--output``):

- ``example_data.csv``: one row per sample, with the columns of
  ``lipocharts.table_template()`` (sample id, age, sex, the 112 lipoprotein
  variables and the 15 MetSCORE metabolites). Values are read from the
  reports with the package readers: lipoproteins with
  ``lipocharts.inputs.read_bruker_files``, metabolites with
  ``metscore.bruker_input.prepare_bruker_input`` (the values MetSCORE uses).
- ``bruker/``: copies of the report pairs of the samples given with
  ``--bruker`` (default sample_001, sample_005 and sample_008). The other pairs
  are used only to build the table.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import pandas as pd
from metscore.bruker import read_bruker_report
from metscore.bruker_input import prepare_bruker_input

from lipocharts import table_template
from lipocharts.inputs import SAMPLE_ID, read_bruker_files

OUTPUT = Path("src/lipocharts/data/examples")
BRUKER_SAMPLES = ("sample_001", "sample_005", "sample_008")
KINDS = ("lipoproteins", "metabolites")


def build_table(clean_dir: Path, covariates: pd.DataFrame) -> pd.DataFrame:
    """Return the example table read from the report pairs in ``clean_dir``."""
    lipoproteins = read_bruker_files(sorted(clean_dir.glob("*.xml"))).data
    columns = list(table_template().columns)
    metabolites = []
    for sample_id in lipoproteins[SAMPLE_ID]:
        row = prepare_bruker_input(
            read_bruker_report(clean_dir / f"{sample_id}_metabolites.xml"),
            read_bruker_report(clean_dir / f"{sample_id}_lipoproteins.xml"),
        )
        metabolites.append(row.loc[:, [c for c in row.columns if c in columns]])
    metabolite_table = pd.concat(metabolites, ignore_index=True)
    shared = (set(metabolite_table.columns) & set(lipoproteins.columns)) - {SAMPLE_ID}
    table = lipoproteins.merge(
        metabolite_table.drop(columns=sorted(shared)), on=SAMPLE_ID, validate="1:1"
    )
    covariates = covariates.loc[:, [SAMPLE_ID, "age", "sex"]]
    if set(covariates[SAMPLE_ID]) != set(table[SAMPLE_ID]):
        raise ValueError("The covariates and the reports have different samples.")
    table = table.merge(covariates, on=SAMPLE_ID, validate="1:1")
    return table.loc[:, columns].sort_values(SAMPLE_ID, ignore_index=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean_dir", type=Path)
    parser.add_argument("covariates", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--bruker", nargs="+", default=list(BRUKER_SAMPLES))
    args = parser.parse_args(argv)

    table = build_table(args.clean_dir, pd.read_csv(args.covariates))
    args.output.mkdir(parents=True, exist_ok=True)
    table.to_csv(args.output / "example_data.csv", index=False)

    bruker_dir = args.output / "bruker"
    bruker_dir.mkdir(exist_ok=True)
    for sample_id in args.bruker:
        for kind in KINDS:
            name = f"{sample_id}_{kind}.xml"
            shutil.copyfile(args.clean_dir / name, bruker_dir / name)
    print(f"example_data.csv: {len(table)} samples x {table.shape[1]} columns")
    print(f"bruker/: {len(args.bruker)} report pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
