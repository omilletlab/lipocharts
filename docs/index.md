# LipoCharts

LipoCharts places each NMR lipoprotein value of a sample (Bruker IVDr,
B.I.LISA, 112 parameters) within an age- and sex-specific reference population
(ages 20-90). For each value it returns a quantile position score (QPS) from 0 to 1.
For each sample it makes a *Metabolic Health Report* (PDF) and a QPS profile,
which also include MetSCORE. The reference population and its models are
described in Conde, Gil-Redondo et al., *eBioMedicine* 2025;122:106021 (see
[Methods](methods.md)).

The Python package and the command are named `lipocharts`.

**Web app:** <https://lipocharts.streamlit.app/>

!!! warning "Not a risk estimator"
    Quantile positions describe where a value lies in the reference population.
    They are not a cardiovascular risk estimate and must not be used as one.

## Installation

LipoCharts requires Python 3.11 or newer. Its `metscore` dependency is installed
from GitHub. With [uv](https://docs.astral.sh/uv/), from a clone of the
repository:

```bash
git clone https://github.com/omilletlab/lipocharts.git
cd lipocharts
uv sync --extra app          # without "--extra app": no graphical interface
```

With pip, install `metscore` first, because pip does not read uv's sources:

```bash
python -m pip install "metscore @ git+https://github.com/omilletlab/metscore@v1.0.1"
python -m pip install ".[app]"
```

## Quick start

```bash
lipocharts examples          # example files: de-identified real samples
lipocharts score lipocharts-examples/example_data.csv --id-column sample_id
lipocharts report lipocharts-examples/example_data.csv --id-column sample_id
lipocharts gui               # the same in the browser
```

```python
import pandas as pd
import lipocharts

data = pd.read_csv("lipocharts-examples/example_data.csv")
scores = lipocharts.score(data, id_column="sample_id")
```

## Contents

- [Methods](methods.md): reference population, QPS, MetSCORE, cut-offs,
  validation and known issues, with references.
- [Command line](cli.md): `score`, `report`, `models`, `examples`, `gui`.
- [Report](report.md): what each page of the PDF and the profile show.
- [Graphical interface](gui.md): the Streamlit app.
- [API reference](api.md): the Python interface.
- [Deployment](deployment.md): releases, Streamlit Community Cloud and this
  site.
- [Changelog](changelog.md).
- Development: the export of the reference tables, the example data and the
  app style.

## Citation

Cite Conde, Gil-Redondo et al. (2025) and, when you use the MetSCORE results,
Gil-Redondo et al. (2024). See [References](methods.md#references) and
`CITATION.cff` in the repository.

## License

Academic and non-commercial research use. Commercial use requires prior
written authorization from CIC bioGUNE (see `LICENSE` in the repository).
