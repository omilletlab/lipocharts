"""Warning and exception categories used by lipocharts."""


class LipochartsWarning(UserWarning):
    """A result was computed but some values are missing or adjusted.

    Examples: a variable without a reference table, a derived variable with a
    missing component, or missing input values. Filter with
    ``warnings.simplefilter("error", LipochartsWarning)`` to turn these into
    errors.
    """


class MetscoreInputError(ValueError):
    """MetSCORE cannot be computed: its inputs are missing or incomplete.

    Raised by the report functions when MetSCORE is requested but the
    metabolite values (or the Bruker metabolite reports) are missing. The
    message says what is missing, without suggesting how to proceed:
    interfaces catch this type to add their own hint. In Python, pass
    ``metscore=False`` to make the reports without MetSCORE.
    """
