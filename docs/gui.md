# Graphical interface

LipoCharts's Streamlit app does in the browser what `lipocharts report`
does: QPS of each sample, the Metabolic Health Report (PDF) and the QPS
profile, plus MetSCORE. The same app runs on your computer or on Streamlit
Community Cloud. It is a thin layer over the Python API: reading, pairing,
validation and computation are done by the same functions as the CLI, so
results are identical.

The public web app is at <https://lipocharts.streamlit.app/>.

## Running it locally

```bash
uv sync --extra app        # or: uv pip install 'lipocharts[app]'
uv run lipocharts gui     # opens http://localhost:8501; stop with Ctrl+C
```

`lipocharts gui` works from any directory. It passes the app settings to
Streamlit itself: uploads up to 20 MB per file, no usage statistics, the
theme, and the app is reachable only from this computer (`localhost`).

## Look and feel

- Header: a band of its own (`st.html`), with the laboratory logo and the
  CIC bioGUNE logo, each linked to its website; the name *LipoCharts*
  ("Lipo" light in the text colour, "Charts" bold in the primary colour);
  *Metabolic Health Report* as subtitle; and one sentence saying what the
  app is. Below it: a short introduction (what the app does and what you
  get), the privacy note, a folded *How to use*, and the references of the
  reference-population paper and of MetSCORE, with their DOIs linked. The
  visible name is one constant, `lipocharts.report.APP_NAME`, used by the
  app and the PDF (a test checks that the README and these docs match it).
- Streamlit's native theme, defined in `src/lipocharts/app/settings.py`
  (`APP_OPTIONS`): primary colour taken from the laboratory logo (`#356B9E`),
  sans-serif font, base font size 17 px, visible widget borders. Only scalar
  theme options are used, because the launcher passes them as command-line
  flags. The content is a centred column of at most 1100 px, made with
  native containers.
- Own CSS is limited to the header band: its styles are in
  `app/ui.py` (`HEADER_CSS`) and every selector starts with `.lc-header`, so
  they apply only inside it; no Streamlit class is styled. One more rule,
  `TOP_SPACE_CSS`, reduces the blank space above the page; it selects the
  main container by its test id (`stMainBlockContainer`), and if Streamlit
  renames it the rule matches nothing and the default spacing returns. A
  test checks both.
- Every control has a help text (the "?" next to it; a test checks it).
- Footer: the LipoCharts version, the reference model, the scope note ("For
  research use. This is not a cardiovascular risk estimate.") and *Start
  again*.
- The full specification (colours, typography, components and texts) is in
  [App style](development/app-style.md).

## Using it

1. **Data.** Either Bruker XML reports (several samples at once, in any
   order: the lipoprotein report of each sample and, for MetSCORE, its
   metabolite report; they are paired by sample name, as in the CLI, and the
   pairing is shown), or one CSV/XLSX table (one row per sample). *Download a
   table template* gives an empty CSV with every column the report needs
   (`lipocharts.inputs.table_template`). *Try the example* runs the
   examples (de-identified real samples, see
   [Example data](development/examples.md)); for Bruker reports, the age
   and sex of the example samples are filled in, so it runs in one click,
   and *Download the example reports (ZIP)* gives the three report pairs. *Compute MetSCORE* can be switched off when the
   metabolite values are not available.
2. **Age and sex.** For Bruker reports: per sample, in an editable table
   (age as a number, sex chosen from female/male) or filled from a metadata
   table (`sample_id`, `age`, `sex`; sex as female/male or F/M, read with
   `normalize_sex`). For a table: the columns that hold them. Assumed values
   are possible only by choosing *Assume one value for all samples*; they are
   marked as ASSUMED on screen and in every output.
3. **Report options.** Logos in the PDF and report date.
4. **Compute.** Next to the button, a checklist says what is ready and what
   is missing (data, lipoprotein variables, MetSCORE inputs, age and sex, e.g.
   "Age: missing for 2 samples"); assumed values are listed as ready but
   marked. Missing variables are input columns only (a missing `LDL5_LDL2`
   is shown as its missing component). The button is enabled only when
   everything is ready. The checks use the API (`missing_input_variables`,
   `missing_metscore_variables`,
   `metscore_for_report`) and count empty age and sex cells; the values
   themselves are validated by the API when computing.

**Compute** shows a results table, one row per sample (sex, age and
MetSCORE). The table is also the sample selector. Exactly one row is always
selected, the first by default. Clicking any cell of another row selects that
row and shows that sample below. With many samples, the table's search icon
(top right, on hover) finds a sample, and clicking a column name sorts by it.
With several samples, a side panel shows which sample is on screen ("Sample 5
of 120"). Its *Previous* and *Next* buttons move through the samples in the
order of the input table and move the table's selection with them. Two links
jump to the results table and to the sample view, so changing sample does not
need scrolling.

For the selected sample, the app shows the same elements as the report
(heatmap of QPS, calculated parameters, MetSCORE with its bands; the note on
MetSCORE is shown as text, without the reference, which is under
*References*), the QPS profile and the table of QPS.

Downloads: report (PDF) and QPS profile (PNG) per sample; results (CSV: the
output of `lipocharts score` plus `MetSCORE`); and, with several samples, a
ZIP with all reports and the results table, in two steps. *Prepare all
reports (ZIP)* makes it, with a progress bar ("Preparing reports: 12 of 40");
it takes about a second and 0.66 MB per sample, built in memory. Then a
message says that the ZIP is ready, and the button becomes *Download all
reports (ZIP)*, in the primary colour, which saves it. (A one-click download
that makes the file when pressed was tried. It shows only a spinner, with no
idea of the time left, so it was not kept.) The ZIP is offered for up to 100
samples (`settings.ZIP_MAX_SAMPLES`), so that a large batch cannot
exhaust the memory of a hosted app. For larger batches, `lipocharts report`
writes the reports to a folder.

Errors show the message of the API, which names the sample and the value.

## Privacy

Uploaded files and results are not stored or recorded by the app: they are
kept only for the open page (Streamlit session) and discarded when it is
closed or reloaded, or with *Start again*. The app uses no shared Streamlit
caches (`st.cache_data`/`st.cache_resource`) for sample data. Bruker XML
reports are read through temporary files (the Bruker reader works on files),
deleted as soon as they have been read, also on error.

## Deploying

The same app runs on Streamlit Community Cloud. See [Deployment](deployment.md).
