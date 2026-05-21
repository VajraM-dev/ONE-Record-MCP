"""Five auth strategies + per-base-url registry.

Confused-deputy guard: strategy is bound to a specific base_url at config load.
Tool calls whose target URI host doesn't match any configured node are refused
before any network I/O.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import urlparse

import httpx

from onerecord_mcp.cache.redis import RedisTokenCache
from onerecord_mcp.config import (
    BasicAuth,
    BearerAuth,
    MTLSAuth,
    NodeConfig,
    OAuth2Auth,
    PassthroughAuth,
)
from onerecord_mcp.onerecord.secrets import SecretNotFound, from_env

# Token refresh buffer — refresh 30s before expiry to avoid races.
TOKEN_REFRESH_BUFFER_SECONDS = 30

_log = logging.getLogger(__name__)


class AuthError(RuntimeError):
    pass


class UnknownNodeError(RuntimeError):
    """Confused-deputy guard hit — host not in registry."""


def host_of(url: str) -> str:
    """Return the netloc (host[:port]) of a URL."""
    return urlparse(url).netloc


class AuthStrategy(Protocol):
    base_url: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]: ...

    def httpx_client_kwargs(self) -> dict | None:
        """Optional per-strategy httpx transport (mTLS). Default None."""
        ...


@dataclass
class BearerStrategy:
    base_url: str
    token_env: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        token = from_env(self.token_env)
        return {"Authorization": f"Bearer {token}"}

    def httpx_client_kwargs(self) -> dict | None:
        return None


@dataclass
class BasicStrategy:
    base_url: str
    username_env: str
    password_env: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        u = from_env(self.username_env)
        p = from_env(self.password_env)
        token = base64.b64encode(f"{u}:{p}".encode()).decode()
        return {"Authorization": f"Basic {token}"}

    def httpx_client_kwargs(self) -> dict | None:
        return None


@dataclass
class OAuth2Strategy:
    base_url: str
    client_id_env: str
    client_secret_env: str
    token_url: str
    scope: str | None = None
    cache: RedisTokenCache | None = None

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        client_id = from_env(self.client_id_env)
        cache_key = f"oauth2:{self.base_url}:{client_id}"
        if self.cache is not None:
            cached = await self.cache.get(cache_key)
            if cached is not None:
                return {"Authorization": f"Bearer {cached}"}

        token, ttl = await self._fetch_token(client_id)
        if self.cache is not None and ttl > TOKEN_REFRESH_BUFFER_SECONDS:
            await self.cache.set(cache_key, token, ttl - TOKEN_REFRESH_BUFFER_SECONDS)
        return {"Authorization": f"Bearer {token}"}

    async def _fetch_token(self, client_id: str) -> tuple[str, int]:
        client_secret = from_env(self.client_secret_env)
        data = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        if self.scope:
            data["scope"] = self.scope
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(self.token_url, data=data)
        if r.status_code >= 400:
            raise AuthError(f"oauth2 token fetch failed: {r.status_code}")
        body = r.json()
        token = body.get("access_token")
        ttl = int(body.get("expires_in", 3600))
        if not token:
            raise AuthError("oauth2 response missing access_token")
        return token, ttl

    def httpx_client_kwargs(self) -> dict | None:
        return None


@dataclass
class MTLSStrategy:
    base_url: str
    cert_path: str
    key_path: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        return {}

    def httpx_client_kwargs(self) -> dict | None:
        # httpx accepts (cert, key) tuple via the `cert=` arg on the client.
        return {"cert": (self.cert_path, self.key_path)}


@dataclass
class PassthroughStrategy:
    base_url: str
    header_name: str = "X-Upstream-Authorization"

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        target = self.header_name.lower()
        value = next((v for k, v in request_headers.items() if k.lower() == target), None)
        if not value:
            raise AuthError(
                f"passthrough strategy requires caller-supplied header: {self.header_name}"
            )
        return {"Authorization": value}

    def httpx_client_kwargs(self) -> dict | None:
        return None


@dataclass
class AuthRegistry:
    by_host: dict[str, AuthStrategy] = field(default_factory=dict)

    def add(self, strategy: AuthStrategy) -> None:
        h = host_of(strategy.base_url)
        if not h:
            raise AuthError(f"invalid base_url, cannot extract host: {strategy.base_url}")
        self.by_host[h] = strategy

    def resolve_for_uri(self, uri: str) -> AuthStrategy:
        h = host_of(uri)
        strategy = self.by_host.get(h)
        if strategy is None:
            raise UnknownNodeError(h)
        return strategy


def build_strategy(node: NodeConfig, cache: RedisTokenCache | None) -> AuthStrategy:
    a = node.auth
    if isinstance(a, BearerAuth):
        return BearerStrategy(base_url=node.base_url, token_env=a.token_env)
    if isinstance(a, BasicAuth):
        return BasicStrategy(
            base_url=node.base_url,
            username_env=a.username_env,
            password_env=a.password_env,
        )
    if isinstance(a, OAuth2Auth):
        return OAuth2Strategy(
            base_url=node.base_url,
            client_id_env=a.client_id_env,
            client_secret_env=a.client_secret_env,
            token_url=a.token_url,
            scope=a.scope,
            cache=cache,
        )
    if isinstance(a, MTLSAuth):
        return MTLSStrategy(base_url=node.base_url, cert_path=a.cert_path, key_path=a.key_path)
    if isinstance(a, PassthroughAuth):
        return PassthroughStrategy(base_url=node.base_url, header_name=a.header_name)
    raise AuthError(f"unknown auth type: {type(a).__name__}")


def build_registry(nodes, cache: RedisTokenCache | None) -> AuthRegistry:
    reg = AuthRegistry()
    for n in nodes:
        reg.add(build_strategy(n, cache))
    return reg


def known_secret_values(strategies: list[AuthStrategy]) -> list[str]:
    """Resolve and return secret values from env for redaction scanning.

    Skips MTLSStrategy (file paths, not inline secrets) and PassthroughStrategy
    (secrets come from request headers, handled by header-strip redaction).
    A missing env var is logged as a warning — it does NOT crash the server.
    """
    values: list[str] = []
    for s in strategies:
        env_vars: list[str] = []
        if isinstance(s, BearerStrategy):
            env_vars = [s.token_env]
        elif isinstance(s, BasicStrategy):
            env_vars = [s.username_env, s.password_env]
        elif isinstance(s, OAuth2Strategy):
            env_vars = [s.client_id_env, s.client_secret_env]
        for name in env_vars:
            try:
                values.append(from_env(name))
            except SecretNotFound:
                _log.warning("known_creds_preload: env var not set, skipping", extra={"env": name})
    return values
