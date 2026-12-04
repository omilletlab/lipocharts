# API reference

The public API is what `import lipocharts` exposes (`lipocharts.__all__`) and the
report functions in `lipocharts.report` (`lipocharts.report.__all__`). Each entry
below is shown under the path to import it from. The functions under
[Lower-level functions](#lower-level-functions) are used by the command line and the
GUI. They are documented for completeness and may change between versions.

```python
import lipocharts
from lipocharts.report import make_reports
```

## Columns recognised by `score()`

`score()` takes one row per sample. Columns are handled as follows:

| Column | Handling |
|---|---|
| `id_column` (optional) | Copied to the output and used in messages. |
| `age` (or `age_column`) | Required, numeric (years). Truncated and limited to 20-90 for the table lookup; flagged in the output. Absent only with `assume_age`. |
| `sex` (or `sex_column`) | Required: `male`, `female`, `M` or `F`, any letter case. Absent only with `assume_sex`. |
| One of the 113 phase-1 variables (e.g. `LDCH`, `l2pn`) | Matched ignoring letter case; must be numeric. Two columns for the same variable are an error. Scored. |
| `LDL5_LDL2` | Computed from `L5PN / L2PN` when both are present; a given `LDL5_LDL2` must then agree with it (error otherwise). Without its components it is used as given. |
| A known variable without a reference table (e.g. `TC`, `AIP_NMR`; see `variables.csv`) | Output column of NA plus a `LipochartsWarning`. |
| Any other column (e.g. metabolites, notes) | Ignored, without warning. |

Missing values in a scored column give NA plus a `LipochartsWarning`.

## Model id in the output

`score()` stores the reference model id in `result.attrs["model_id"]`.
pandas `attrs` are experimental and are dropped by many operations, such as
`pd.concat` or `DataFrame.merge`, and they are not written to CSV or XLSX.
To keep the model id with the results, use `score(..., include_model_id=True)`.
It adds a `model_id` column after the covariates (the CLI always does).

## Constants

| Name | Value | Meaning |
|---|---|---|
| `lipocharts.__version__` | e.g. `0.1.0` | Installed package version (shown in the report footer and the app). |
| `lipocharts.DEFAULT_MODEL_ID` | `general_population_20_90_20250717` | Reference model used when none is given. |
| `lipocharts.report.APP_NAME` | `LipoCharts` | Name shown to users. |
| `lipocharts.report.REPORT_TITLE` | `Metabolic Health Report` | Title of the per-sample report. |
| `lipocharts.report.RESULTS_CSV` | `lipocharts_results.csv` | Name of the results table inside the ZIP of `reports_zip`. |

## Scoring

::: lipocharts.score

::: lipocharts.quantile_position

The report needs all 113 phase-1 variables (`LDL5_LDL2` may be given or
derived from `L5PN` and `L2PN`). `missing_variables()` lists the variables that
are missing. `missing_input_variables()` lists instead the input columns to add: a
missing `LDL5_LDL2` is replaced by its missing components. The report error
(API and CLI) and the app's checklist use the second one.

::: lipocharts.missing_variables

::: lipocharts.missing_input_variables

## Reference models and variables

::: lipocharts.load_model

::: lipocharts.list_models

::: lipocharts.ReferenceModel

::: lipocharts.load_variables

::: lipocharts.variables.Variable

## Reading inputs

The command-line interface and the GUI share these functions. Bruker reports are paired by
sample (from their content, not their file names), MetSCORE is computed for each
pair, and age and sex are added from a metadata table.
`read_bruker_uploads` takes file contents held in memory (e.g. uploads). The
Bruker reader works on files, so the contents are written to a temporary directory
that is deleted as soon as they have been read, also on error.

::: lipocharts.read_lipoprotein_report

::: lipocharts.read_lipoprotein_reports

::: lipocharts.bruker.LipoproteinReport

::: lipocharts.read_bruker_files

::: lipocharts.read_bruker_uploads

::: lipocharts.BrukerInput

::: lipocharts.merge_metadata

::: lipocharts.table_template

## MetSCORE

MetSCORE is computed by the [`metscore`](https://github.com/omilletlab/metscore)
package.

::: lipocharts.metscore_from_table

::: lipocharts.metscore_from_bruker

::: lipocharts.missing_metscore_variables

## Reports

::: lipocharts.report.make_reports

::: lipocharts.report.prepare_reports

::: lipocharts.report.prepare_report_samples

::: lipocharts.report.ReportBatch

::: lipocharts.report.ReportSample

::: lipocharts.report.write_reports

::: lipocharts.report.write_report

::: lipocharts.report.ReportFiles

::: lipocharts.report.report_figure

### In memory

The GUI uses these. They give the same files as `write_reports`, as bytes, and each panel
of the page as a separate figure drawn by the same functions.

::: lipocharts.report.render_report

::: lipocharts.report.RenderedReport

::: lipocharts.report.reports_zip

::: lipocharts.report.heatmap_figure

::: lipocharts.report.calculated_figure

::: lipocharts.report.metscore_figure

::: lipocharts.report.sample_profile_figure

::: lipocharts.report.sample_table

## Warnings and errors

::: lipocharts.LipochartsWarning

::: lipocharts.MetscoreInputError

## Lower-level functions

The command line and the GUI use these. They may change between versions.

### Covariates

::: lipocharts.covariates.normalize_sex

::: lipocharts.covariates.resolve_age

::: lipocharts.covariates.AgeResolution

### Scoring internals

::: lipocharts.tabular.score_frames

::: lipocharts.tabular.ScoredData

::: lipocharts.tabular.score_table

::: lipocharts.derived.compute_derived

### Files

::: lipocharts.bruker.classify_bruker_files

::: lipocharts.io.read_table

::: lipocharts.io.write_table

::: lipocharts.io.csv_bytes
