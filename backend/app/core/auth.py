"""Single-owner Supabase Auth gate for the API.

Every /api route except the SMS webhook (its own X-API-Key) depends on
``get_current_user``. Verification is local: tokens are checked against
Supabase's JWKS endpoint (current ES256/RS256 projects) or, for legacy
HS256 projects, against SUPABASE_JWT_SECRET. When OWNER_USER_ID is set,
only that Supabase user id passes; empty means any authenticated user
(sign-up stays disabled in the Supabase dashboard, so that is this owner).

Auth is inactive (dependency passes) only when it is not enforced: local
dev against a plain Postgres with no Supabase URL, and the test suite.
In production it fails closed (503 when misconfigured, 401 without a
valid token).
"""

from functools import lru_cache

import jwt
from fastapi import Header, HTTPException

from app.core.config import Settings, get_settings


@lru_cache
def _jwks_client(supabase_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        f"{supabase_url}/auth/v1/.well-known/jwks.json",
        cache_jwk_set=True,
        lifespan=600,
    )


def verify_token(token: str, settings: Settings) -> dict:
    """Verify a Supabase access token and return its claims."""
    base_url = settings.effective_supabase_url
    issuer = f"{base_url}/auth/v1" if base_url else None
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    try:
        if header.get("alg") == "HS256":
            if not settings.supabase_jwt_secret:
                raise HTTPException(
                    status_code=503, detail="Auth is not configured on the server"
                )
            claims = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["exp", "sub"]},
            )
        else:
            if not base_url:
                raise HTTPException(
                    status_code=503, detail="Auth is not configured on the server"
                )
            signing_key = _jwks_client(base_url).get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256", "RS256"],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["exp", "sub"]},
            )
    except HTTPException:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc

    owner = settings.owner_user_id.strip()
    if owner and claims.get("sub") != owner:
        raise HTTPException(status_code=403, detail="Not the account owner")
    return claims


async def get_current_user(
    authorization: str | None = Header(default=None),
) -> dict | None:
    settings = get_settings()
    if not settings.auth_enforced:
        return None
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing access token")
    return verify_token(authorization.removeprefix("Bearer ").strip(), settings)
