class ScheduleNotFoundError(Exception):
    """The requested event or note does not exist."""


class ScheduleValidationError(Exception):
    """The request is well-formed but breaks a schedule-domain rule (422)."""
