"""Paths to packaged example files.

The examples are real samples of the laboratory's cohort, de-identified: the
Bruker reports carry generic sample ids (``sample_001`` ...) and no
identifying metadata, and ages are whole years. See
``docs/development/examples.md``.
"""

from importlib.resources import files

import pandas as pd

EXAMPLES_DIR = files("lipocharts") / "data" / "examples"
EXAMPLE_BRUKER_DIR = EXAMPLES_DIR / "bruker"

#: Samples with packaged Bruker report pairs.
EXAMPLE_BRUKER_SAMPLES = ("sample_001", "sample_005", "sample_008")

#: Bruker B.I.LISA lipoprotein report of sample_001.
EXAMPLE_LIPOPROTEINS_XML = EXAMPLE_BRUKER_DIR / "sample_001_lipoproteins.xml"

#: Bruker metabolite report (B.I.QUANT-PS) of sample_001.
EXAMPLE_METABOLITES_XML = EXAMPLE_BRUKER_DIR / "sample_001_metabolites.xml"

#: Every packaged Bruker report: the lipoprotein and metabolite report of
#: each sample in ``EXAMPLE_BRUKER_SAMPLES``.
EXAMPLE_BRUKER_FILES = tuple(
    EXAMPLE_BRUKER_DIR / f"{sample}_{kind}.xml"
    for sample in EXAMPLE_BRUKER_SAMPLES
    for kind in ("lipoproteins", "metabolites")
)

#: Table of ten samples: sample id, age, sex, the 112 lipoprotein variables and
#: the 15 MetSCORE metabolites (the columns of ``table_template()``).
EXAMPLE_DATA_CSV = EXAMPLES_DIR / "example_data.csv"

#: File name of `example_metadata` when exported next to the Bruker reports.
EXAMPLE_METADATA_CSV = "metadata.csv"


def example_metadata() -> pd.DataFrame:
    """Age and sex of the samples with packaged Bruker reports.

    The reports do not contain them; they are taken from the example table,
    so the Bruker example can be run as it is (`lipocharts examples` writes
    them to ``bruker/metadata.csv``, and the app fills them in).

    Returns
    -------
    pandas.DataFrame
        Columns ``sample_id``, ``age`` and ``sex``, one row per sample in
        ``EXAMPLE_BRUKER_SAMPLES``.

    Examples
    --------
    >>> list(example_metadata().columns)
    ['sample_id', 'age', 'sex']
    """
    with EXAMPLE_DATA_CSV.open("rb") as source:
        table = pd.read_csv(source, usecols=["sample_id", "age", "sex"])
    rows = table.set_index("sample_id").loc[list(EXAMPLE_BRUKER_SAMPLES)]
    return rows.reset_index()[["sample_id", "age", "sex"]]
