import logging

from app.main import _SuppressModelsProbe


def _record(method: str, path: str) -> logging.LogRecord:
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=0,
        msg='"%s %s HTTP/1.1" %d',
        args=(("127.0.0.1", 1234), method, path, "1.1", 404),
        exc_info=None,
    )
    return record


def test_models_probe_get_is_filtered():
    assert _SuppressModelsProbe().filter(_record("GET", "/v1/models")) is False


def test_other_requests_pass():
    f = _SuppressModelsProbe()
    assert f.filter(_record("GET", "/health")) is True
    assert f.filter(_record("GET", "/api/dashboard/events/count")) is True
    assert f.filter(_record("POST", "/v1/models")) is True
