"""Cognito JWT authentication for the LLM Orchestrator.

Provides:
- UserPrincipal: resolved identity from a verified access token
- get_current_user: FastAPI dependency that validates Bearer tokens

Token type: Cognito access tokens (not ID tokens).
Access tokens carry sub + client_id + token_use; no email claim by default.
The internal user_id DB resolution happens in PR C via the user_identities table.
"""

import asyncio
import logging
import os
from dataclasses import dataclass
from functools import lru_cache

import requests
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

logger = logging.getLogger("orchestrator.auth")

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class UserPrincipal:
    """Resolved identity from a verified Cognito access token.

    sub is the stable Cognito user UUID. It maps to user_identities.provider_user_id
    in the user_data database (wired in PR C).
    """

    sub: str


@lru_cache(maxsize=1)
def _fetch_jwks(jwks_url: str) -> dict:
    """Fetch Cognito public keys. Cached for the process lifetime.

    lru_cache(maxsize=1) means one cached result per unique jwks_url string.
    Clear the cache for key rotation via _fetch_jwks.cache_clear().
    """
    resp = requests.get(jwks_url, timeout=5)
    resp.raise_for_status()
    return resp.json()


def _verify_token(token: str, jwks_url: str, client_id: str, issuer: str) -> dict:
    """Verify a Cognito RS256 access token. Returns decoded claims on success.

    Raises jose.JWTError for any verification failure — caller maps to HTTP 401.

    Steps:
    1. Peek at the token header to extract the key ID (kid).
    2. Find the matching public key in the JWKS, retrying once on cache miss
       to handle key rotation.
    3. Verify RS256 signature and issuer. Cognito access tokens do not use
       the standard aud field, so audience verification is disabled; instead
       the client_id claim and token_use claim are checked manually.
    """
    unverified_header = jwt.get_unverified_header(token)

    kid = unverified_header.get("kid")
    if not kid:
        raise JWTError("Token header missing 'kid'")

    jwks = _fetch_jwks(jwks_url)
    key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)

    if key_data is None:
        # Possible key rotation — clear cache and retry once
        _fetch_jwks.cache_clear()
        jwks = _fetch_jwks(jwks_url)
        key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key_data is None:
            raise JWTError(f"No matching public key for kid={kid!r}")

    claims = jwt.decode(
        token,
        key_data,
        algorithms=["RS256"],
        issuer=issuer,
        options={"verify_aud": False},  # Cognito access tokens use client_id, not aud
    )

    # Manual access token validation
    if claims.get("client_id") != client_id:
        raise JWTError("Token client_id mismatch")
    if claims.get("token_use") != "access":
        raise JWTError("Expected access token, got id token")

    return claims


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> UserPrincipal:
    """FastAPI dependency: verify a Cognito access token, return a UserPrincipal.

    Uses HTTPBearer(auto_error=False) so we control the error response shape
    (401 with {"error": "..."}) rather than FastAPI's default 403.

    Raises HTTPException(401) for any auth failure. Detail strings are
    deliberately generic to avoid leaking token internals in error responses.
    Raises HTTPException(503) if the Cognito JWKS endpoint is unreachable.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = credentials.credentials

    region = os.getenv("COGNITO_REGION", "")
    pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    client_id = os.getenv("COGNITO_CLIENT_ID", "")
    jwks_url = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}/.well-known/jwks.json"
    issuer = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}"

    loop = asyncio.get_running_loop()
    try:
        claims = await loop.run_in_executor(
            None, _verify_token, token, jwks_url, client_id, issuer
        )
    except JWTError:
        # Log at warning without exc_info to avoid writing token content to logs
        logger.warning("JWT verification failed")
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    except requests.RequestException as exc:
        logger.error("Failed to fetch Cognito JWKS: %s", exc)
        raise HTTPException(status_code=503, detail="Authentication service unavailable")

    sub = claims.get("sub")
    if not sub:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return UserPrincipal(sub=sub)
