# LipoCharts

LipoCharts places each NMR lipoprotein value of a sample (Bruker IVDr,
B.I.LISA, 112 parameters) within an age- and sex-specific reference population
(ages 20-90). For each value it returns a quantile position score (QPS) from 0 to 1.
For each sample it makes a *Metabolic Health Report* (PDF) and a QPS profile,
which also include MetSCORE. The reference population and its models are
described in Conde, Gil-Redondo et al., *eBioMedicine* 2025;122:106021.

The Python package and the command are named `lipocharts`. There are three
ways to use it: a Python API, a command-line interface, and a graphical
interface (a Streamlit app that runs on your computer or on Streamlit
Community Cloud).

**Web app:** <https://lipocharts.streamlit.app/>

> **Not a risk estimator.** Quantile positions describe where a value lies in
> the reference population. They are not a cardiovascular risk estimate.

> **Research use only.** LipoCharts is a research tool, not for clinical use.
> You are responsible for the data you upload or process with it.

## Installation

LipoCharts requires Python 3.11 or newer and is not on PyPI. Its `metscore`
dependency is installed from GitHub (tag `v1.0.1`). With
[uv](https://docs.astral.sh/uv/), from a clone of this repository:

```bash
git clone https://github.com/omilletlab/lipocharts.git
cd lipocharts
uv sync                     # API and command line
uv sync --extra app         # plus the graphical interface
```

With pip, install `metscore` first, because pip does not read uv's sources:

```bash
python -m pip install "metscore @ git+https://github.com/omilletlab/metscore@v1.0.1"
python -m pip install ".[app]"    # or "." without the graphical interface
```

## Quick start

```bash
lipocharts examples                      # example files (de-identified real samples)
lipocharts score lipocharts-examples/example_data.csv --id-column sample_id
lipocharts report lipocharts-examples/bruker/*.xml --metadata lipocharts-examples/bruker/metadata.csv
lipocharts gui                           # graphical interface (needs the app extra)
```

With uv, prefix the commands with `uv run`.

```python
import pandas as pd
import lipocharts
from lipocharts.report import make_reports

data = pd.read_csv("lipocharts-examples/example_data.csv")
scores = lipocharts.score(data, id_column="sample_id")
make_reports(data, "reports", id_column="sample_id")
```

## Documentation

The documentation covers methods, the command line, the report, the
graphical interface, the API and deployment. Read it locally with
`uv run mkdocs serve`. The documentation site is at
<https://omilletlab.github.io/lipocharts/>.

## Validation

Quantile position scores are bit-identical to those of the legacy R code they
replace (golden tests in `tests/`). MetSCORE comes from the `metscore`
package. On the example samples it agrees with the legacy R model within
1e-8.

## Citation

If you use LipoCharts, please cite the article that describes the reference
population and its models:

> Conde R, Gil-Redondo R, Bizkarguenaga M, et al. Age- and sex-specific
> lipoprotein profiles in general and cardiometabolic population cohorts.
> *eBioMedicine*. 2025;122:106021.
> [doi:10.1016/j.ebiom.2025.106021](https://doi.org/10.1016/j.ebiom.2025.106021)

If you use the MetSCORE results, please also cite:

> Gil-Redondo R, Conde R, Bruzzone C, et al. MetSCORE: a molecular metric to
> evaluate the risk of metabolic syndrome based on serum NMR metabolomics.
> *Cardiovasc Diabetol*. 2024;23:272.
> [doi:10.1186/s12933-024-02363-3](https://doi.org/10.1186/s12933-024-02363-3)

Citation metadata are in [CITATION.cff](CITATION.cff).

## License

This software is available for academic and non-commercial research use.
Commercial use requires prior written authorization from CIC bioGUNE. See
[LICENSE](LICENSE).

## Development

```bash
uv sync                      # .venv with the package and the dev/docs tools
uv run pytest                # tests (including doctests)
uv run ruff check            # lint
uv run ruff format           # format code
uv run mkdocs serve          # documentation at http://127.0.0.1:8000
```

Changes are listed in [CHANGELOG.md](CHANGELOG.md).
