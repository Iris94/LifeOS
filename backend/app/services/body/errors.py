class BodyNotFoundError(Exception):
    """The requested workout, log or food entry does not exist."""


class BodyValidationError(Exception):
    """The request is well-formed but breaks a body-domain rule (422)."""
