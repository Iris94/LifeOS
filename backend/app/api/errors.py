"""Shared domain-error → HTTP mapping for API routers.

Domain services raise their own NotFound/Validation errors (they must not
depend on FastAPI); every router maps them the same way: 404 / 422.
"""

from fastapi import HTTPException


def raise_service_error(
    exc: Exception,
    *,
    not_found_error: type[Exception],
    validation_error: type[Exception],
) -> None:
    if isinstance(exc, not_found_error):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, validation_error):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise exc
