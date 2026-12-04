# Report

`lipocharts report` (or `lipocharts.report.make_reports` in Python) writes,
for each sample:

- `<id>_report.pdf`: one A4 page;
- `<id>_qps_profile.png` (300 dpi) and `<id>_qps_profile.svg`: the
  individual QPS profile.

Existing files are not replaced without `--overwrite`. Everything is
validated before any file is written.

## Requirements

- All 113 phase-1 variables. `LDL5_LDL2` may be given or derived from `L5PN`
  and `L2PN`. If any is missing, the error lists them.
- Age and sex for every sample (or explicit assumed values, see below).
- MetSCORE inputs, unless MetSCORE is disabled: the 15 metabolites as columns
  of the table, or the Bruker metabolite report (`plasma_quant_report.xml`)
  of each sample next to its lipoprotein report. If they are missing, the
  API raises `MetscoreInputError` (a `ValueError`) saying what is missing; the
  CLI and the GUI catch it by type and add their own hint. With
  `--no-metscore` (Python: `metscore=False`; GUI: *Compute MetSCORE* off) the
  report is made without MetSCORE and its panel reads "MetSCORE not computed".

## Page content

- Letterhead (logos by default; `--no-logo` or `logos=False` leave them
  out): the laboratory's logo on the left and the logo of CIC bioGUNE, the
  centre the laboratory belongs to, on the right, vertically centred on the
  same line. The laboratory logo (detailed, compact) is drawn somewhat larger
  than the CIC bioGUNE wordmark so both carry a similar visual weight;
  transparent margins are trimmed. Below them, the centred title and a thin
  rule. The title is "Metabolic Health Report" (also the PDF title in its
  metadata, followed by the sample id). The logos are packaged under
  `src/lipocharts/report/assets/`: the laboratory logo as its SVG source
  and a PNG rendered from it (`scripts/render_logo.py`), and the CIC bioGUNE
  logo as PNG. They are
  embedded in the PDF at their native resolution (1784 x 1284 and
  3334 x 1152 px, well above 300 dpi at the printed size).
- Sample data: sample id, sex, age and report date (`--report-date`, default
  today); labels in bold, values in normal weight.
- A visible banner when age or sex were assumed, or when the age was outside
  the reference range (20-90) and the tables of the nearest age were used.
  Without a warning no space is reserved: the heatmap takes the height.
- Heatmap of the lipoprotein parameters: rows are subtypes (Total, HDL,
  HDL-1 ... VLDL-5), columns are particle number and the apolipoproteins and
  lipids; each cell shows the measured value and is coloured by its QPS
  (sequential blues; text colour chosen for contrast). Row labels and grid
  together span the page content margins.
- Calculated parameters: Apo-B/Apo-A1, LDL-Chol/HDL-Chol and
  log2(HD/LD-LDL), where HD/LD-LDL = `LDL5_LDL2` = L5PN/L2PN; coloured by QPS.
- A short caption under each bottom panel: the meaning of
  log2(HD/LD-LDL) > 0 (more LDL-5 than LDL-2 particles) and of the MetSCORE
  ends (not a diagnosis).
- Full-width notes, marked as informative only: the literature cut-offs
  (ApoB/ApoA1, LDL/HDL; see
  [Methods](methods.md#calculated-parameters-and-cut-offs)), that
  log2(HD/LD-LDL) > 0 is a descriptive threshold, the reported association of
  the ratio with higher BMI, and the MetSCORE bands; then numbered references.
- MetSCORE gauge (0-1), computed by the `metscore` package. A thin outer ring
  shows the legacy bands, Optimal (< 0.25), Moderate (< 0.5), High (< 0.75)
  and Very High, in Okabe-Ito green, yellow, orange and vermillion
  (`#009E73`, `#F0E442`, `#E69F00`, `#D55E00`). Checked with a colour-vision
  deficiency simulator (worst pair distance 11 for deuteranopia, above the
  usual minimum of 8). Yellow and orange have low contrast on white, so band
  names are always written and segments have a thin grey edge. The inner ring
  is filled up to the value, and the band name is written under the value.
  The value and the band name are sized to the gauge (not in fixed points),
  so they keep clear of the ring and of each other at any panel size, in the
  PDF and on screen.
  The bands are display categories of the legacy report; description and
  reference come from the `metscore` package documentation
  (Gil-Redondo et al., 2024; see [Methods](methods.md#metscore)).
- Footer: model, LipoCharts version, reference and, once, "This report is
  not a cardiovascular risk estimate."

## Individual QPS profile

Two panels: QPS along particle classes from largest (VLDL-1) to smallest
(HDL-4), one line per component (apolipoproteins solid, lipids dashed); and
the totals per lipoprotein class with the ratios Apo-B/Apo-A1 and
LDL-Chol/HDL-Chol. Colour-blind-safe Okabe-Ito colours plus distinct markers.

## Differences from the legacy report

- Colour-blind-safe colours in the profile (the legacy used red/green bands).
- Text colour in the heatmap chosen by contrast with the cell.
- Letterhead with two logos (laboratory and centre) instead of the centre's
  logo alone; MetSCORE bands with their names shown.
- The cut-offs block is a neutral literature note, not "reference ranges".
- Assumed values and out-of-range ages are shown visibly.
- MetSCORE comes from the `metscore` package, not from the legacy R model.
- File names do not include the date: `<id>_report.pdf`.
