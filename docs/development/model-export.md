# Reference table export

The reference quantiles come from legacy R objects (`.rds`). They are plain
tables of QGAM predictions at integer ages, not fitted models, so they are
exported as tables and loaded by Python without R.

## Regenerate

From the repository root, with the legacy material in `reference/r_report`
(git-ignored, not distributed):

```bash
Rscript scripts/r/export_reference_models.R [legacy_report_dir]
```

Requires base R and `jsonlite`. The script:

1. Reads the general-population table and the `LDL5_LDL2` table.
2. Keeps the phase-1 variables: the 112 Bruker parameters plus `LDL5_LDL2`.
3. Checks the grid is complete (113 variables x 2 sexes x ages 20-90) and that
   probabilities and values strictly increase.
4. Writes every number with 17 significant digits (`sprintf("%.17g")`), which
   identifies a binary64 double uniquely: any correctly rounding parser
   (Python, NumPy, C) recovers exactly the same double. Shorter forms are not
   used because R's own parser is not always correctly rounded, so a shorter
   string that round-trips in R can parse to a neighbouring double in Python.
5. Re-reads the CSV and stops unless it is `identical()` to the source tables.

The output is deterministic: the same inputs and R version give byte-identical
files.

## Files

| File | Content |
|---|---|
| `src/lipocharts/data/models/<model_id>/quantiles.csv` | One row per variable, sex and age: `p1..p5` (probabilities), `q1..q5` (quantile values). |
| `src/lipocharts/data/models/<model_id>/manifest.json` | Model id, schema version, mapping to legacy column names, source files with sha256 and probabilities, sha256 of `quantiles.csv`. |
| `src/lipocharts/data/variables.csv` | Variable dictionary (128 variables): code, label, group, unit, origin (`bruker`, `derived_nmr`, `lab`, `derived_lab`), formula, formula status, source and phase. |

Units follow the Bruker report: `*PN` in nmol/L, `ABA1` and `LDHD` unitless,
all other Bruker parameters in mg/dL. `LDL5_LDL2 = L5PN / L2PN` is a unitless
ratio, with no logarithm.

## Variables not exported

15 further variables are present in the legacy tables but not exported.
`variables.csv` lists all 128 variables; its `phase` column marks the 113
exported (`1`), the 14 defined in Supplementary Table S12 and not yet exported
(`2`), and `LDLHDL`, which has no known definition (empty).
