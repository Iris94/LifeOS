class ProjectNotFoundError(ValueError):
    """The requested project or document does not exist."""


class ProjectValidationError(ValueError):
    """The request is well-formed but breaks a projects-domain rule (422)."""


class ProjectBusyError(ValueError):
    """The agent is already working on this project (409)."""
