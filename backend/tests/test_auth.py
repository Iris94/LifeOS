import json
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

import app.core.auth as auth_module
from app.core.config import Settings

SECRET = "test-secret-for-hs256-signing-1234567890"
SUPABASE_URL = "https://example.supabase.co"


def make_settings(**overrides) -> Settings:
    kwargs = {
        "_env_file": None,
        "app_env": "debug",
        "database_url": "postgresql+asyncpg://test:test@localhost:5432/test",
        "supabase_url": SUPABASE_URL,
        "supabase_jwt_secret": SECRET,
        "owner_user_id": "owner-1",
        "auth_required": True,
    }
    kwargs.update(overrides)
    return Settings(**kwargs)


def hs256_token(sub: str = "owner-1") -> str:
    return jwt.encode(
        {
            "sub": sub,
            "aud": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        SECRET,
        algorithm="HS256",
    )


@pytest.fixture
def enforced(monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(auth_module, "get_settings", lambda: settings)
    return settings


def test_supabase_url_derived_from_pooler_username():
    settings = Settings(
        _env_file=None,
        app_env="debug",
        auth_required=None,
        database_url="postgresql+asyncpg://postgres.abc123ref:pw@aws-0-eu.pooler.supabase.com:5432/postgres",
    )
    assert settings.effective_supabase_url == "https://abc123ref.supabase.co"
    assert settings.auth_enforced is True


def test_plain_local_postgres_does_not_enforce_auth():
    settings = Settings(
        _env_file=None,
        app_env="debug",
        auth_required=None,
        database_url="postgresql+asyncpg://lifeos:lifeos@localhost:5432/lifeos",
    )
    assert settings.effective_supabase_url == ""
    assert settings.auth_enforced is False


def test_production_enforces_even_without_derivation():
    settings = Settings(
        _env_file=None,
        app_env="production",
        auth_required=None,
        database_url="postgresql+asyncpg://lifeos:lifeos@localhost:5432/lifeos",
    )
    assert settings.auth_enforced is True


def test_api_open_when_auth_not_enforced(client):
    assert client.get("/api/domains").status_code == 200


def test_missing_token_rejected_when_enforced(client, enforced):
    response = client.get("/api/domains")
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing access token"


def test_valid_owner_token_passes(client, enforced):
    response = client.get(
        "/api/domains", headers={"Authorization": f"Bearer {hs256_token()}"}
    )
    assert response.status_code == 200


def test_other_user_rejected_when_owner_set(client, enforced):
    response = client.get(
        "/api/domains",
        headers={"Authorization": f"Bearer {hs256_token('someone-else')}"},
    )
    assert response.status_code == 403


def test_garbage_token_rejected(client, enforced):
    response = client.get(
        "/api/domains", headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert response.status_code == 401


def test_expired_token_rejected(client, enforced):
    expired = jwt.encode(
        {
            "sub": "owner-1",
            "aud": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "exp": int(time.time()) - 10,
        },
        SECRET,
        algorithm="HS256",
    )
    response = client.get(
        "/api/domains", headers={"Authorization": f"Bearer {expired}"}
    )
    assert response.status_code == 401


def test_es256_token_verified_via_jwks_key(monkeypatch):
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(public_key))
    jwk["kid"] = "test-key"
    jwk["alg"] = "ES256"
    signing_key = jwt.PyJWK.from_dict(jwk)

    class FakeJwksClient:
        def get_signing_key_from_jwt(self, token):
            return signing_key

    monkeypatch.setattr(
        auth_module, "_jwks_client", lambda url: FakeJwksClient()
    )
    token = jwt.encode(
        {
            "sub": "owner-1",
            "aud": "authenticated",
            "iss": f"{SUPABASE_URL}/auth/v1",
            "exp": int(time.time()) + 3600,
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )
    claims = auth_module.verify_token(token, make_settings())
    assert claims["sub"] == "owner-1"


def test_webhook_keeps_its_own_key_gate_when_auth_enforced(
    client, enforced, monkeypatch
):
    from app.api import webhooks as webhooks_module

    monkeypatch.setattr(
        webhooks_module, "get_settings", lambda: SimpleNamespace(sms_webhook_key="s3cret")
    )
    denied = client.post(
        "/api/webhooks/sms",
        json={"sender": "Bank", "raw_text": "anything"},
        headers={"X-API-Key": "wrong"},
    )
    # The webhook's own key check answers, not the user-JWT gate.
    assert denied.status_code == 401
    assert denied.json()["detail"] == "Invalid API key"
