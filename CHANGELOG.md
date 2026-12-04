# Changelog

All notable changes to LipoCharts are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
`MAJOR.MINOR.PATCH`.

## [Unreleased]

### Changed

- `metscore` (v1.0.1) is a direct dependency on a GitHub commit, in the package
  metadata and in the Community Cloud requirements. `pip install` now gets it
  without a previous step and never looks for it on PyPI.

## [1.0.0] - 2026-12-04

First version: a Python port of the legacy R workflow
that reproduces its results exactly (phase 1).

### Added

- Quantile position scores (QPS) of the 112 Bruker B.I.LISA lipoprotein
  parameters and the derived ratio `LDL5_LDL2 = L5PN / L2PN`. They use the age- and
  sex-specific reference tables of Conde, Gil-Redondo et al. (2025), model
  `general_population_20_90_20250717`. The tables are exported from the legacy
  R objects to versioned CSV with a manifest and checksums.
- Results bit-identical to the legacy R code (golden tests).
- Python API: `lipocharts.score`, Bruker report readers, input assembly,
  MetSCORE through the `metscore` package (v1.0.1), and the report functions
  in `lipocharts.report`.
- Command line: `lipocharts score`, `report`, `models`, `examples` and `gui`.
- Per-sample *Metabolic Health Report* (A4 PDF) and QPS profile (PNG and SVG),
  with colour-blind-safe colours.
- Graphical interface (Streamlit) for local use and Streamlit Community Cloud.
  The results table selects the sample shown: a click on any cell selects its
  row. A side panel moves between samples, and the ZIP of all reports (up to 100
  samples) is prepared with a progress bar, then downloaded.
- `reports_zip(progress=...)`: a callback to follow the progress of the ZIP.
- Example data: de-identified real samples (a table of ten samples and three
  Bruker report pairs).
- A dictionary of the 128 legacy variables, with origin, formula, unit and
  source.
- Documentation: methods with references, command line, report, graphical
  interface, API reference, deployment.

### Differences from the legacy R workflow

- Age and sex are required per sample. Assumed values must be requested
  explicitly and are marked in every output.
- Errors name the samples and values. NA results come with a warning
  instead of passing silently.
- MetSCORE comes from the `metscore` package instead of the legacy R model.
- Known legacy behaviours (tails, age truncation, the `LDL5_LDL2` table, the
  log2(HD/LD-LDL) threshold) are documented in Methods, not changed.
