"""Page elements shared by the app: header, help, checklist, errors, footer.

Look and feel come from Streamlit's native theme (`settings.APP_OPTIONS`) and
Markdown (colours, icons). The only own HTML and CSS is the header band
(`header_html`): its styles apply only inside it (every selector starts with
``.lc-header``), plus one documented rule for the space above the page
(`TOP_SPACE_CSS`). No Streamlit class is styled.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass

import streamlit as st

from lipocharts import __version__
from lipocharts.app import state
from lipocharts.app.settings import APP_OPTIONS, PRIMARY_COLOR, ZIP_MAX_SAMPLES
from lipocharts.exceptions import MetscoreInputError
from lipocharts.models import DEFAULT_MODEL_ID
from lipocharts.report import APP_NAME, ASSETS, CENTRE_LOGO, REPORT_TITLE

LAB_URL = "https://www.omilletlab.com/"
CENTRE_URL = "https://www.cicbiogune.es/"
#: The laboratory logo as vector graphics (sharp at any size on screen).
LAB_LOGO_SVG = "lab-logo.svg"

#: One sentence under the name in the header: what the app is.
TAGLINE = (
    "Where each NMR lipoprotein value of a sample lies in an age- and "
    "sex-specific reference population, with MetSCORE."
)

INTRO = (
    "For each of the 112 lipoprotein parameters of a sample (Bruker IVDr), "
    f"{APP_NAME} gives its **quantile position score (QPS)**, from 0 to 1, in "
    "the reference population of the same sex and age (ages 20-90). "
    "**MetSCORE** is a score from 0 (asymptomatic profile) to 1 (metabolic "
    "syndrome profile) from NMR metabolites and lipoproteins."
)
OUTPUTS = (
    f"For each sample you get the **{REPORT_TITLE}** (PDF: heatmap of the "
    "lipoprotein QPS, calculated parameters and MetSCORE) and the individual "
    "**QPS profile** (PNG); for all samples, a **results table** (CSV)."
)
REFERENCES = (
    "**Reference population:** Conde R, Gil-Redondo R, et al. Age- and "
    "sex-specific lipoprotein profiles in general and cardiometabolic "
    "population cohorts. *eBioMedicine* 2025;122:106021. "
    "[doi:10.1016/j.ebiom.2025.106021](https://doi.org/10.1016/j.ebiom.2025.106021)",
    "**MetSCORE:** Gil-Redondo R, Conde R, Bruzzone C, et al. MetSCORE: a "
    "molecular metric to evaluate the risk of metabolic syndrome based on "
    "serum NMR metabolomics. *Cardiovasc Diabetol* 2024;23:272. "
    "[doi:10.1186/s12933-024-02363-3](https://doi.org/10.1186/s12933-024-02363-3)",
)
HOW_TO_USE = f"""\
1. **Data.** Either upload the Bruker XML reports of one or several samples,
   in any order: the lipoprotein report (`lipo_results.xml`) of each sample
   and, for MetSCORE, its metabolite report (`plasma_quant_report.xml`). They
   are paired by sample name, and the pairing is shown. Or upload one table
   (CSV or Excel) with one row per sample: the 112 lipoprotein variables
   (Bruker codes), age, sex and, for MetSCORE, the metabolites. *Download a
   table template* gives the columns. *Try the example* runs an example made
   of de-identified real samples from the laboratory's cohort. Switch off
   *Compute MetSCORE* if the metabolite values are not available.
2. **Age and sex.** Bruker reports do not contain them: type them in the
   table, or upload a metadata table (columns `sample_id`, `age`, `sex`) to
   fill it. For a table, choose the columns that hold them. If they are not
   known, you can assume one value for all samples: it is marked as ASSUMED
   on screen and in every output, and the QPS depend on it. Ages outside
   20-90 use the reference tables of the nearest age, and this is marked.
3. **Report options.** Logos in the PDF and the report date.
4. **Compute.** The list next to the button shows what is ready and what is
   missing; the button works once everything is ready. Then click a sample
   in the results table to see its report, its QPS profile and its QPS
   table, and download its files. With several samples, the side panel
   moves to the previous or next sample. To get every report and the results
   table in one file (up to {ZIP_MAX_SAMPLES} samples), press *Prepare all
   reports (ZIP)*, wait for the bar, then press *Download all reports (ZIP)*.
"""
PRIVACY_NOTE = (
    "**Your data are not kept.** Uploaded files and results are not stored or "
    "recorded by this app. They are discarded when you close or reload this "
    "page, or press *Start again*: download anything you want to keep."
)
SCOPE_NOTE = (
    "Research tool, not for clinical use. This is not a cardiovascular risk "
    "estimate. You are responsible for the data you upload."
)

#: Added to `MetscoreInputError` messages, which say what is missing.
METSCORE_HINT = (
    "Add the metabolite values (or the Bruker metabolite reports), or switch "
    'off "Compute MetSCORE" in step 1 to make the reports without MetSCORE.'
)

#: Errors the API raises for problems in the input (shown as such).
INPUT_ERRORS = (ValueError, FileNotFoundError, ImportError)


@dataclass(frozen=True, slots=True)
class Check:
    """One line of the checklist next to the Compute button.

    ``ready`` lines do not block computing; ``assumed`` marks a ready line
    that relies on assumed values.
    """

    label: str
    text: str
    ready: bool
    assumed: bool = False


#: The only CSS rule outside the header band: less blank space above the
#: page (Streamlit's default top padding is about 6rem). It selects the main
#: container by its test id; if Streamlit renames it, the rule matches nothing
#: and the page keeps the default spacing.
TOP_SPACE_CSS = '[data-testid="stMainBlockContainer"] { padding-top: 2.5rem; }'

_TEXT_COLOR = APP_OPTIONS["theme.textColor"]
#: Styles of the header band; every selector starts with ``.lc-header``.
HEADER_CSS = f"""
.lc-header {{
  display: flex; align-items: center; justify-content: space-between;
  flex-wrap: wrap; gap: 1rem 2rem; padding: 1.25rem 1.75rem;
  border-radius: 0.75rem; border: 1px solid #D5E0EC;
  border-bottom: 4px solid {PRIMARY_COLOR};
  background: linear-gradient(135deg, #EAF1F8 0%, #F8FAFC 70%);
}}
.lc-header .lc-logo {{ display: block; line-height: 0; }}
.lc-header .lc-logo img {{ display: block; height: auto; }}
.lc-header .lc-logo-lab img {{ width: 140px; }}
.lc-header .lc-logo-centre img {{ width: 190px; }}
.lc-header .lc-title {{ flex: 1 1 22rem; text-align: center; }}
.lc-header .lc-name {{
  margin: 0; padding: 0; font-size: 2.9rem; line-height: 1.05;
  letter-spacing: -0.02em; color: {_TEXT_COLOR};
}}
.lc-header .lc-name-first {{ font-weight: 300; }}
.lc-header .lc-name-second {{ font-weight: 700; color: {PRIMARY_COLOR}; }}
.lc-header .lc-subtitle {{
  margin: 0.35rem 0 0; font-size: 0.9rem; font-weight: 600;
  letter-spacing: 0.16em; text-transform: uppercase; color: #52606D;
}}
.lc-header .lc-tagline {{
  margin: 0.7rem auto 0; max-width: 34rem; font-size: 1rem; color: {_TEXT_COLOR};
}}
"""


def _wordmark(name: str) -> str:
    """The name in two parts (before and from its second capital letter)."""
    match = re.fullmatch(r"([A-Z][a-z]*)([A-Z].*)", name)
    first, second = match.groups() if match else (name, "")
    return (
        f'<span class="lc-name-first">{html.escape(first)}</span>'
        f'<span class="lc-name-second">{html.escape(second)}</span>'
    )


def _logo(file: str, mime: str, url: str, alt: str, kind: str) -> str:
    data = base64.b64encode((ASSETS / file).read_bytes()).decode("ascii")
    return (
        f'<a class="lc-logo lc-logo-{kind}" href="{url}" target="_blank" '
        f'rel="noopener noreferrer" title="{html.escape(alt)}">'
        f'<img src="data:{mime};base64,{data}" alt="{html.escape(alt)}"></a>'
    )


def header_html() -> str:
    """The header band: linked logos, name, subtitle and one sentence."""
    lab = _logo(
        LAB_LOGO_SVG,
        "image/svg+xml",
        LAB_URL,
        "Precision Medicine & Metabolism Lab (website)",
        "lab",
    )
    centre = _logo(
        CENTRE_LOGO, "image/png", CENTRE_URL, "CIC bioGUNE (website)", "centre"
    )
    return (
        f"<style>{HEADER_CSS}{TOP_SPACE_CSS}</style>"
        f'<header class="lc-header">{lab}'
        '<div class="lc-title">'
        f'<h1 class="lc-name">{_wordmark(APP_NAME)}</h1>'
        f'<p class="lc-subtitle">{html.escape(REPORT_TITLE)}</p>'
        f'<p class="lc-tagline">{html.escape(TAGLINE)}</p>'
        f"</div>{centre}</header>"
    )


def header() -> None:
    """Header band, introduction, privacy note, help and references."""
    st.html(header_html())
    st.markdown(INTRO)
    st.markdown(OUTPUTS)
    st.info(PRIVACY_NOTE, icon=":material/lock:")
    with st.expander("How to use", icon=":material/help:"):
        st.markdown(HOW_TO_USE)
    with st.expander("References", icon=":material/menu_book:"):
        for reference in REFERENCES:
            st.markdown(reference)
    st.markdown(f":gray[{SCOPE_NOTE}]")


def step(number: int, title: str, anchor: str | None = None) -> None:
    """Numbered step heading with a divider (and an anchor, if given)."""
    st.subheader(f"{number} · {title}", anchor=anchor or False, divider="gray")


def checklist(checks: list[Check]) -> None:
    """What is ready and what is missing, one line each."""
    for check in checks:
        if not check.ready:
            icon = ":red[:material/cancel:]"
        elif check.assumed:
            icon = ":orange[:material/warning:]"
        else:
            icon = ":green[:material/check_circle:]"
        st.markdown(f"{icon} **{check.label}:** {escape(check.text)}")


def show_error(heading: str, error: Exception) -> None:
    """Show an error: a plain heading and the API message (sample and value)."""
    if isinstance(error, INPUT_ERRORS):
        message = str(error)
        if isinstance(error, MetscoreInputError):
            message = f"{message} {METSCORE_HINT}"
        st.error(f"**{heading}**\n\n{escape(message)}")
        return
    st.error(
        f"**{heading}**\n\nAn unexpected error occurred. If it persists, "
        "please report it with the details below (they may include sample "
        "names: remove them first)."
    )
    with st.expander("Details"):
        st.code(f"{type(error).__name__}: {error}", language=None)


def show_warnings(messages: tuple[str, ...], *, expanded: bool = True) -> None:
    """Warnings from the API: results were computed, but something is missing."""
    if not messages:
        return
    label = f"{len(messages)} warning(s)"
    with st.expander(label, expanded=expanded, icon=":material/warning:"):
        for message in messages:
            st.warning(escape(message))


def escape(text: str) -> str:
    """Text shown literally in Markdown (sample ids may contain * _ $ ...)."""
    return re.sub(r"([\\`*_{}\[\]<>#|~$])", r"\\\1", text)


def footer() -> None:
    """Version, reference model, scope note and the *Start again* button."""
    st.divider()
    left, right = st.columns([4, 1], vertical_alignment="center")
    text = f"{APP_NAME} {__version__} · reference model {DEFAULT_MODEL_ID} · "
    left.markdown(f":gray[{escape(text + SCOPE_NOTE)}]")
    right.button(
        "Start again",
        on_click=state.reset,
        width="stretch",
        help="Forget the uploaded files and results of this page.",
    )
