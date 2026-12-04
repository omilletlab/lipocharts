# Example data

The examples packaged with lipocharts (`lipocharts examples`, *Try the
example* in the app) are **real samples from the laboratory's cohort,
de-identified**:

- `example_data.csv`: ten samples (`sample_001` to `sample_010`; five women
  and five men, aged 24 to 85, MetSCORE in all four bands), with the columns
  of the table template: `sample_id`, `age` (whole years), `sex`, the 112
  lipoprotein variables (Bruker codes) and the 15 metabolites MetSCORE needs.
- `bruker/`: the lipoprotein report and the metabolite report of `sample_001`,
  `sample_005` and `sample_008`.

Age and sex do not come from the Bruker reports; they are given with the
samples, and ages are whole years. For the Bruker example they are taken from
the table (`lipocharts.resources.example_metadata`): `lipocharts examples`
writes them to `bruker/metadata.csv`, and the app fills them in, so the
example runs as it is.

## De-identification

`scripts/anonymize_bruker_examples.py` changes only these metadata of each
Bruker report; every other byte is kept, so the measured values are untouched:

| Field | Original content | Replaced by |
|---|---|---|
| `SAMPLE@name` | sample identifier | `sample_NNN` |
| `SAMPLE@date` | acquisition date | `01-Jan-2000 00:00:00` |
| `SAMPLE@project` | project name | `lipocharts example (de-identified)` |
| `RESULTS@version` | version number and build timestamp | version number only (`Version 1.0.0`) |

Kept: `SAMPLE@type` (sample matrix), `QUANTIFICATION@version` and the software
name in `RESULTS@version` (the reader uses them to detect the report type),
and every `PARAMETER` with its values, limits and reference ranges. The
reports have no XML comments.

The script reads the original metadata from the files when it runs (it
contains none of them) and then checks that the XML trees are identical
except for the fields above, that the values read are identical, and that no
text of the removed metadata (whole values or their tokens of three or more
characters) remains in the cleaned files.

## How the examples are built

```bash
uv run python scripts/anonymize_bruker_examples.py RAW_DIR CLEAN_DIR
uv run python scripts/build_examples.py CLEAN_DIR COVARIATES_CSV
```

- `RAW_DIR`: the original report pairs, named `sample_NNN_lipoproteins.xml`
  and `sample_NNN_metabolites.xml`. They stay outside the repository (locally
  in the git-ignored `reference/examples-real/bruker_raw/`).
- `CLEAN_DIR`: a temporary directory outside the repository.
- `COVARIATES_CSV`: `sample_id`, `sex` and `age` of each sample; nothing else
  is read from it.

`build_examples.py` reads the table values from the cleaned reports with the
package readers (lipoproteins with `lipocharts.inputs.read_bruker_files`,
metabolites with `metscore.bruker_input.prepare_bruker_input`, the values
MetSCORE uses) and copies the three packaged pairs. The other seven pairs are
used only for the table and are not packaged.

The table is built from the reports, not taken from an existing data table,
because the latter had zero values replaced by small positive ones
(imputation): the reports give the measured values.

## Validation (`tests/test_examples.py`)

- The three report pairs give exactly the values of their table rows, and
  the same QPS. MetSCORE of each pair equals that of its table row exactly;
  for the whole table it agrees within 1e-12 (several rows are predicted in
  one matrix product, which rounds differently in the last place).
- MetSCORE of the ten samples agrees with the legacy R model
  (`tests/data/metscore_check.csv`, column `MetSCORE_R`) within 1e-8; the
  largest difference is about 5e-10.
- The packaged reports carry the replacement metadata above.
