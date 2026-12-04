"""Reference quantile positions for NMR lipoprotein parameters.

Given a lipoprotein value, age and sex, ``lipocharts`` returns the position
(0-1) of that value within an age- and sex-specific reference population.
It is not a cardiovascular risk estimator.
"""

from importlib.metadata import version

from lipocharts.bruker import read_lipoprotein_report, read_lipoprotein_reports
from lipocharts.exceptions import LipochartsWarning, MetscoreInputError
from lipocharts.inputs import (
    BrukerInput,
    merge_metadata,
    read_bruker_files,
    read_bruker_uploads,
    table_template,
)
from lipocharts.metscore_adapter import (
    metscore_from_bruker,
    metscore_from_table,
    missing_metscore_variables,
)
from lipocharts.models import (
    DEFAULT_MODEL_ID,
    ReferenceModel,
    list_models,
    load_model,
)
from lipocharts.qps import quantile_position
from lipocharts.tabular import missing_input_variables, missing_variables, score
from lipocharts.variables import load_variables

__version__ = version("lipocharts")

__all__ = [
    "DEFAULT_MODEL_ID",
    "BrukerInput",
    "LipochartsWarning",
    "MetscoreInputError",
    "ReferenceModel",
    "__version__",
    "list_models",
    "load_model",
    "load_variables",
    "merge_metadata",
    "metscore_from_bruker",
    "metscore_from_table",
    "missing_input_variables",
    "missing_metscore_variables",
    "missing_variables",
    "quantile_position",
    "read_bruker_files",
    "read_bruker_uploads",
    "read_lipoprotein_report",
    "read_lipoprotein_reports",
    "score",
    "table_template",
]
