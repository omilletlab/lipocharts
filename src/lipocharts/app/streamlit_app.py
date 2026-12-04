"""Entry point of the Streamlit app.

Run locally with ``lipocharts gui``. On Streamlit Community Cloud, set this
file as the main file; dependencies come from ``requirements.txt`` next to it.
"""

import streamlit as st

from lipocharts.app import inputs_view, results_view, ui
from lipocharts.app.settings import CONTENT_WIDTH
from lipocharts.report import APP_NAME, ASSETS, LAB_LOGO


def main() -> None:
    """Run the page: header, input steps, results and footer."""
    st.set_page_config(
        page_title=APP_NAME, page_icon=str(ASSETS / LAB_LOGO), layout="wide"
    )
    # A centred column of at most CONTENT_WIDTH pixels (native containers).
    with (
        st.container(horizontal_alignment="center"),
        st.container(width=CONTENT_WIDTH),
    ):
        ui.header()
        draft = inputs_view.render()
        results_view.render(draft)
        ui.footer()


main()
