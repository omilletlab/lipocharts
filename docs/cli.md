# Command-line interface

```text
lipocharts score INPUT... [-o OUTPUT] [--overwrite] [--strict] [--model ID]
lipocharts report INPUT... [-o OUTPUT_DIR] [--no-metscore] [--no-logo]
                   [--report-date YYYY-MM-DD] [--overwrite] [--strict] [--model ID]
lipocharts models
lipocharts examples [DESTINATION] [--overwrite]
lipocharts gui
```

Try it with the examples (de-identified real samples, see
[Example data](development/examples.md)):

```bash
lipocharts examples                      # writes ./lipocharts-examples/
lipocharts score lipocharts-examples/example_data.csv --id-column sample_id
```

## `score`

Computes quantile position scores (QPS) and writes a CSV or XLSX file
(default `lipocharts_scores.csv`; an existing file is never replaced without
`--overwrite`). The output has the id, the covariate columns (`sex`,
`sex_assumed`, `age`, `age_used`, `age_truncated`, `age_clamped`,
`age_assumed`), `model_id`, and one QPS column per variable. CSV numbers are
written with full precision.

### Table input

One `.csv` or `.xlsx` file, one row per sample, with age and sex columns
(`--age-column`, `--sex-column`; default `age` and `sex`) and the variables as
columns (see [Columns recognised by `score()`](api.md#columns-recognised-by-score)).
`--id-column` names the sample identifier column.

### Bruker input

One or more B.I.LISA `lipo_results.xml` files. The reports do not contain age
or sex, so give them with:

- `--age` and `--sex`, for a single file;
- `--metadata FILE`, a CSV/XLSX with columns `sample_id`, `age` and `sex`
  (the `sample_id` is the sample name of the report). Every report needs a
  row; rows without a report are ignored with a warning.

### Assumed values

`--assume-age` and `--assume-sex` give a value for all samples when the age or
sex is not available. They are only accepted when the column is absent, and
the output marks them (`age_assumed`, `sex_assumed`).

### Warnings and errors

Errors (invalid input, unknown sex, missing age, an existing output file...)
are printed as `lipocharts: error: ...` with exit status 2, and nothing is
written. Warnings (NA results: missing values, variables without a reference
table, derived variables with missing components) are printed as
`lipocharts: warning: ...`; the output is written. With `--strict`, warnings
are errors.

## `report`

Writes one PDF report and one QPS profile (PNG and SVG) per sample in
`OUTPUT_DIR` (default `lipocharts_reports`); see [Report](report.md).
Inputs and the age, sex and assumed-value options are those of `score`. For
Bruker input, give each sample's lipoprotein report and its metabolite report
(`plasma_quant_report.xml`, for MetSCORE) in any order; they are paired by
sample name.

```bash
lipocharts report lipocharts-examples/bruker/sample_001_*.xml --age 40 --sex male
lipocharts report lipocharts-examples/bruker/*.xml --metadata lipocharts-examples/bruker/metadata.csv
lipocharts report lipocharts-examples/example_data.csv --id-column sample_id
```

```bash
lipocharts report lipocharts-examples/example_data.csv --id-column sample_id --no-metscore
```

## `models`

Lists the packaged reference models (the default is marked).

## `gui`

Starts the graphical interface on this computer and opens it in the browser
(needs the `app` extra; see [Graphical interface](gui.md)). Stop it with Ctrl+C.

## `examples`

Exports the example files: `example_data.csv` (ten samples, with the
metabolites for MetSCORE) and, in `bruker/`, the lipoprotein and metabolite
reports of three of them (`sample_001`, `sample_005`, `sample_008`) with
`metadata.csv`, their age and sex (taken from the table; the reports do not
contain them), for `--metadata`. They are
de-identified real samples from the laboratory's cohort; see
[Example data](development/examples.md).
