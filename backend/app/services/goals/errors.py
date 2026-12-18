class GoalNotFoundError(Exception):
    """The requested goal does not exist."""


class GoalValidationError(Exception):
    """The request is well-formed but breaks a goals-domain rule (422)."""
