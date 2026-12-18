class CarNotFoundError(Exception):
    """The requested vehicle or entry does not exist."""


class CarValidationError(Exception):
    """The request is well-formed but breaks a car-domain rule (422)."""


class CarCatalogError(Exception):
    """The external vehicle catalog (NHTSA vPIC) could not be reached or
    returned nothing usable (502 at the API layer)."""
