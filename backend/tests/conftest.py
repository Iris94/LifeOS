import os

# Test environment must be in place before any app module is imported
# (settings/database/engine are created at import time). No real database
# is contacted: API tests override get_db with an in-memory fake session.
os.environ.setdefault("APP_ENV", "debug")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
)
os.environ.setdefault("CORS_ORIGINS", "http://testserver")
# The suite calls the API without user tokens; auth behaviour itself is
# covered in test_auth.py by switching enforcement on per-test.
os.environ.setdefault("AUTH_REQUIRED", "false")

from cryptography.fernet import Fernet

os.environ.setdefault("FERNET_KEY", Fernet.generate_key().decode())

import pytest
from fastapi.testclient import TestClient

from fakes import FakeSession


@pytest.fixture
def fake_session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def client(fake_session):
    from app.core.database import get_db
    from app.main import app

    async def override_get_db():
        yield fake_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
