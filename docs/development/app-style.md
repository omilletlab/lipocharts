# App style

This page specifies the look of the LipoCharts app, so that it can be kept
consistent and applied to other apps of the laboratory (first, the
`metscore` app). Each value names the constant that holds it. Those constants
are the source: if this page and the code differ, the code is right and this
page must be updated.

## Principles

- Streamlit's native theme and widgets. No Streamlit class is styled, so
  Streamlit updates do not break the look.
- Own HTML and CSS only in the header band, with every selector scoped to it.
  The one exception is a rule for the space above the page.
- Every control has a help text. Every action says what it does.
- Colour-blind-safe colours in figures. Colour is never the only carrier of
  meaning: band names and icons are always written too.

## Settings

`src/lipocharts/app/settings.py`, `APP_OPTIONS`. These options are passed as
command-line flags by the local launcher (`lipocharts gui`). They are also
written in `.streamlit/config.toml` at the repository root, the only file
Streamlit Community Cloud reads. A test keeps both in sync.

| Option | Value | Why |
|---|---|---|
| `server.maxUploadSize` | 20 (MB) | Bruker reports are small; also set on every uploader. |
| `browser.gatherUsageStats` | false | No usage statistics. |
| `client.toolbarMode` | minimal | Hides developer options. |
| `server.address` (local only, `LOCAL_OPTIONS`) | localhost | The local app is not reachable from the network. |

Only scalar options are used, because list-valued options cannot be passed
as flags.

## Colours

| Role | Value | Constant |
|---|---|---|
| Primary (buttons, toggles, the second half of the name) | `#356B9E`, the blue of the laboratory logo | `PRIMARY_COLOR` |
| Links | `#2A5077` | `theme.linkColor` |
| Text | `#1F2933` | `theme.textColor` |
| Background | `#FFFFFF` | `theme.backgroundColor` |
| Secondary background (inputs, code, tables) | `#F1F5F9` | `theme.secondaryBackgroundColor` |
| Borders (visible on widgets) | `#CBD5E1` | `theme.borderColor`, `theme.showWidgetBorder` |
| Subtitle | `#52606D` | `HEADER_CSS` |
| Header band | gradient `#EAF1F8` → `#F8FAFC`, border `#D5E0EC`, bottom border 4 px primary | `HEADER_CSS` |

Figures (the same in the PDF and on screen, `src/lipocharts/report/figures.py`):

- QPS fill: sequential blues `#d0e1f2` → `#6baed6` → `#08306b` (`QPS_CMAP`).
  The text colour of each cell is black or white, by the luminance of the
  cell.
- MetSCORE bands: Okabe-Ito green `#009E73`, yellow `#F0E442`, orange
  `#E69F00` and vermillion `#D55E00` (`METSCORE_BANDS`), with thin grey edges
  `#8c8c8c` (`BAND_EDGE`). Band names are always written.
- QPS profile: Okabe-Ito colours plus distinct markers.
- Status colours come from Streamlit Markdown: green check (ready), orange
  warning (assumed), red cancel (missing).

## Typography

- Font: `sans-serif` (`theme.font`). Base size 17 px (`theme.baseFontSize`).
- Corner radius: `0.5rem` (`theme.baseRadius`). The header band uses `0.75rem`.
- App name: 2.9 rem, letter spacing -0.02 em. It is split at its second
  capital letter: "Lipo" in weight 300 and the text colour, "Charts" in
  weight 700 and the primary colour (`_wordmark`).
- Subtitle (*Metabolic Health Report*): 0.9 rem, weight 600, upper case,
  letter spacing 0.16 em, subtitle grey.
- Tagline: 1 rem, centred, at most 34 rem wide.

## Layout

- `layout="wide"`, with the content in a centred column of at most 1100 px
  (`CONTENT_WIDTH`) made with native containers.
- Space above the page: `padding-top: 2.5rem` on the main container
  (`TOP_SPACE_CSS`, selected by its test id `stMainBlockContainer`). If
  Streamlit renames it, the rule matches nothing and the default spacing
  returns. A test checks it.
- Page title and icon: the app name and the laboratory logo
  (`st.set_page_config`).

## Header

A band of its own (`header_html`, rendered with `st.html`). From left to right:

1. The laboratory logo (SVG, 140 px wide), linked to the laboratory website.
2. The title block: the name, the subtitle and one sentence saying what the app
   is (`TAGLINE`).
3. The CIC bioGUNE logo (PNG, 190 px wide), linked to the CIC bioGUNE website.

Links open in a new tab (`rel="noopener noreferrer"`). The band wraps on
narrow screens. All its styles are in `HEADER_CSS`, and every selector starts
with `.lc-header`.

Below the band, in this order:

- the introduction (`INTRO`) and what you get (`OUTPUTS`);
- the privacy note, in an info box with a lock icon (`PRIVACY_NOTE`);
- *How to use*, folded (`HOW_TO_USE`);
- *References*, folded, with DOIs linked (`REFERENCES`);
- the scope note, in grey (`SCOPE_NOTE`).

## Components

- Steps: numbered subheadings with a grey divider ("1 · Data", `step`).
- Inputs: native uploaders, radio buttons, select boxes, toggles and a data
  editor. Each has a help text (a test checks it).
- Examples: *Try the example* runs the bundled example in one click. *Download a
  table template* and *Download the example reports (ZIP)* give the files
  behind it.
- Readiness checklist next to the main button (`checklist`): one line per
  item, with an icon and a bold label. The main button (*Compute*,
  `type="primary"`) is enabled only when everything is ready.
- Assumed values: marked as ASSUMED on screen and in every output, with an
  orange warning icon in the checklist.
- Results: a summary table that is also the sample selector
  (`selection_mode` single-row-required plus single-cell). One row is always
  selected, the first by default, and a click on any cell selects its row
  (the cell highlight is cleared, so only the row shown is marked). A grey
  hint explains how to search and sort. There is no separate dropdown. The
  selected sample is shown in tabs (report, QPS profile, QPS table), each with
  its download.
- Side panel (`st.sidebar`), only with several samples: "Sample n of N", the
  sample id, *Previous* and *Next* (which also move the table's selection),
  and links to the results table and the sample view (anchors on their
  headings). It stays in view while scrolling.
- Files that take time (the batch ZIP) are made in a step of their own, so
  that progress can be shown. The step has a button (*Prepare ...*), then a
  progress bar with a count ("Preparing reports: 12 of 40"). When it is done,
  a green message says the file is ready and names the next click. The same
  button place then holds the download button, in the primary colour with a
  download icon. A deferred one-click download was rejected: it shows only a
  spinner and no time left. The batch ZIP is offered for up to
  `ZIP_MAX_SAMPLES` samples; above that the button is disabled and a grey
  note says why and what to do instead.
- Errors (`show_error`): a plain heading and the message of the API, which
  names the sample and the value. Unexpected errors add a folded *Details*
  block and ask the user to remove sample names before reporting it.
  Warnings (`show_warnings`): a folded list with a count.
- Footer (`footer`): a divider, then in grey the app name, its version, the
  reference model and the scope note, with *Start again* on the right.

## Texts

Tone: short sentences, in the second person, saying what happens and what to
do next. Every text is a constant in `src/lipocharts/app/ui.py`.

Privacy note (`PRIVACY_NOTE`), verbatim:

> **Your data are not kept.** Uploaded files and results are not stored or
> recorded by this app. They are discarded when you close or reload this
> page, or press *Start again*: download anything you want to keep.

What it relies on (see [Graphical interface](../gui.md#privacy)):

- Files and results live only in the page's session.
- No shared Streamlit caches hold sample data.
- Bruker uploads go through temporary files that are deleted as soon as they
  have been read, also on error.
- Usage statistics are off.

The note does not claim that data never touch the disk.

Scope note (`SCOPE_NOTE`), verbatim, under the header and in the footer:

> For research use. This is not a cardiovascular risk estimate.
