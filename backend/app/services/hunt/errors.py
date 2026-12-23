class HuntNotFoundError(ValueError):
    """The requested hunt or entry does not exist."""


class HuntValidationError(ValueError):
    """The request is well-formed but breaks a hunt-domain rule (422)."""
