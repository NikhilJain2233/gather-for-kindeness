"""Amazon Cognito JWT verification with JWKS caching and claim validation."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import jwt
from jwt import InvalidTokenError
from jwt.algorithms import RSAAlgorithm

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """Validated Cognito JWT claims extracted for request authentication."""

    sub: str
    token_use: str
    email: str | None
    email_verified: bool | None
    username: str | None
    cognito_groups: tuple[str, ...]
    raw_claims: dict[str, Any]


class JWKSClient:
    """Thread-safe Cognito JWKS public key fetcher with TTL and rotation refresh."""

    def __init__(
        self,
        jwks_url: str,
        *,
        cache_ttl_seconds: int = 3600,
        min_refresh_interval_seconds: int = 60,
        fetcher: Callable[[str], dict[str, Any]] | None = None,
    ) -> None:
        self.jwks_url = jwks_url
        self.cache_ttl_seconds = cache_ttl_seconds
        self.min_refresh_interval_seconds = min_refresh_interval_seconds
        self._fetcher = fetcher or self._default_fetch
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, dict[str, Any]] = {}
        self._expires_at: float = 0.0
        self._last_fetch_at: float = 0.0

    @staticmethod
    def _default_fetch(url: str) -> dict[str, Any]:
        if not url.startswith("https://"):
            raise AuthenticationError("Invalid identity provider JWKS URL scheme.")
        req = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310
        with urllib.request.urlopen(req, timeout=5.0) as resp:  # noqa: S310
            if resp.status != 200:
                raise AuthenticationError("Unable to retrieve identity provider keys.")
            return json.loads(resp.read().decode("utf-8"))

    def _refresh(self, *, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now < self._expires_at and self._keys_by_kid:
            return
        if force and (now - self._last_fetch_at) < self.min_refresh_interval_seconds:
            # Rate-limit forced refreshes on unknown kid to mitigate key-miss DoS
            return

        try:
            jwks_payload = self._fetcher(self.jwks_url)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.error(
                "Failed to fetch Cognito JWKS",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            if self._keys_by_kid and now < self._expires_at + 300:
                # Brief grace period on transient network failure if cached keys exist
                return
            raise AuthenticationError("Unable to verify authentication token.") from exc

        keys = jwks_payload.get("keys", [])
        if not isinstance(keys, list) or not keys:
            raise AuthenticationError("Invalid identity provider key set.")

        self._keys_by_kid = {
            key["kid"]: key for key in keys if isinstance(key, dict) and "kid" in key
        }
        self._last_fetch_at = now
        self._expires_at = now + self.cache_ttl_seconds

    def get_signing_key(self, kid: str) -> Any:
        """Return RSA public key object for the given JWT key ID."""
        with self._lock:
            self._refresh(force=False)
            jwk = self._keys_by_kid.get(kid)
            if jwk is None:
                # Handle Cognito key rotation
                self._refresh(force=True)
                jwk = self._keys_by_kid.get(kid)

        if jwk is None:
            raise AuthenticationError("Invalid token signing key.")

        try:
            return RSAAlgorithm.from_jwk(json.dumps(jwk))
        except Exception as exc:
            raise AuthenticationError("Invalid token signing key.") from exc

    def clear_cache(self) -> None:
        """Clear cached JWKS keys (useful in tests)."""
        with self._lock:
            self._keys_by_kid.clear()
            self._expires_at = 0.0
            self._last_fetch_at = 0.0


class CognitoJWTVerifier:
    """Validates Amazon Cognito JWT signature, issuer, audience/client_id, exp, and token_use."""

    def __init__(
        self,
        settings: Settings,
        jwks_client: JWKSClient | None = None,
    ) -> None:
        self.settings = settings
        self.jwks_client = jwks_client or JWKSClient(
            settings.cognito_jwks_url,
            cache_ttl_seconds=settings.cognito_jwks_cache_ttl_seconds,
        )

    def verify_token(self, token: str) -> TokenClaims:
        """Verify a Cognito JWT and return validated claims."""
        if not token or not token.strip():
            raise AuthenticationError("Missing authentication token.")

        if not self.settings.cognito_user_pool_id or not self.settings.cognito_client_id:
            logger.error("Cognito User Pool ID or Client ID is not configured")
            raise AuthenticationError("Authentication service is not configured.")

        try:
            header = jwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise AuthenticationError("Malformed authentication token.") from exc

        alg = header.get("alg")
        kid = header.get("kid")
        if alg != "RS256" or not isinstance(kid, str) or not kid:
            raise AuthenticationError("Unsupported or invalid token header.")

        public_key = self.jwks_client.get_signing_key(kid)

        try:
            claims = jwt.decode(
                token,
                key=public_key,
                algorithms=["RS256"],
                issuer=self.settings.cognito_issuer,
                leeway=self.settings.cognito_jwt_leeway_seconds,
                options={
                    # Audience is validated explicitly below because Cognito access
                    # tokens carry `client_id` rather than `aud`.
                    "verify_aud": False,
                    "verify_exp": True,
                    "verify_iss": True,
                    "require": ["exp", "iss", "sub", "token_use"],
                },
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("Authentication token has expired.") from exc
        except jwt.InvalidIssuerError as exc:
            raise AuthenticationError("Invalid token issuer.") from exc
        except InvalidTokenError as exc:
            raise AuthenticationError("Invalid authentication token.") from exc

        self._validate_claims(claims)

        groups_raw = claims.get("cognito:groups") or []
        groups = (
            tuple(str(g) for g in groups_raw)
            if isinstance(groups_raw, list)
            else ()
        )

        email_raw = claims.get("email")
        email = str(email_raw).strip().lower() if isinstance(email_raw, str) and email_raw else None

        email_verified_raw = claims.get("email_verified")
        email_verified = (
            bool(email_verified_raw) if isinstance(email_verified_raw, bool) else None
        )

        username_raw = claims.get("cognito:username") or claims.get("username")
        username = str(username_raw) if isinstance(username_raw, str) and username_raw else None

        return TokenClaims(
            sub=str(claims["sub"]),
            token_use=str(claims["token_use"]),
            email=email,
            email_verified=email_verified,
            username=username,
            cognito_groups=groups,
            raw_claims=claims,
        )

    def _validate_claims(self, claims: dict[str, Any]) -> None:
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip():
            raise AuthenticationError("Token missing valid subject claim.")

        token_use = claims.get("token_use")
        if token_use not in self.settings.cognito_allowed_token_uses:
            raise AuthenticationError("Invalid token_use claim.")

        expected_client_id = self.settings.cognito_client_id
        if token_use == "access":
            client_id = claims.get("client_id")
            if client_id != expected_client_id:
                raise AuthenticationError("Invalid token client_id.")
        elif token_use == "id":
            aud = claims.get("aud")
            valid_aud = aud == expected_client_id or (
                isinstance(aud, list) and expected_client_id in aud
            )
            if not valid_aud:
                raise AuthenticationError("Invalid token audience.")


_verifier_lock = threading.Lock()
_cached_verifier: CognitoJWTVerifier | None = None
_cached_verifier_key: tuple[str, str, str] | None = None


def get_jwt_verifier() -> CognitoJWTVerifier:
    """Return a cached CognitoJWTVerifier keyed by Cognito settings."""
    global _cached_verifier, _cached_verifier_key
    settings = get_settings()
    key = (
        settings.aws_region,
        settings.cognito_user_pool_id,
        settings.cognito_client_id,
    )
    with _verifier_lock:
        if _cached_verifier is None or _cached_verifier_key != key:
            _cached_verifier = CognitoJWTVerifier(settings)
            _cached_verifier_key = key
        return _cached_verifier


def reset_jwt_verifier_cache() -> None:
    """Reset the global JWT verifier cache (primarily for tests)."""
    global _cached_verifier, _cached_verifier_key
    with _verifier_lock:
        _cached_verifier = None
        _cached_verifier_key = None

