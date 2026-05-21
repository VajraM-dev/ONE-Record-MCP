"""Five auth strategies + per-base-url registry.

Confused-deputy guard: strategy is bound to a specific base_url at config load.
Tool calls whose target URI host doesn't match any configured node are refused
before any network I/O.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import urlparse

import httpx
import pendulum

from onerecord_mcp.cache.redis import RedisTokenCache
from onerecord_mcp.config import (
    AuthType,
    BasicAuth,
    BearerAuth,
    MTLSAuth,
    NodeConfig,
    OAuth2Auth,
    PassthroughAuth,
)
from onerecord_mcp.onerecord.secrets import from_env

# Token refresh buffer — refresh 30s before expiry to avoid races.
TOKEN_REFRESH_BUFFER_SECONDS = 30


class AuthError(RuntimeError):
    pass


class UnknownNodeError(RuntimeError):
    """Confused-deputy guard hit — host not in registry."""


class AuthStrategy(Protocol):
    base_url: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]: ...

    def httpx_mounts(self) -> dict | None:
        """Optional per-strategy httpx transport (mTLS). Default None."""
        ...


@dataclass
class BearerStrategy:
    base_url: str
    token_env: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        token = from_env(self.token_env)
        return {"Authorization": f"Bearer {token}"}

    def httpx_mounts(self) -> dict | None:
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

    def httpx_mounts(self) -> dict | None:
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

    def httpx_mounts(self) -> dict | None:
        return None


@dataclass
class MTLSStrategy:
    base_url: str
    cert_path: str
    key_path: str

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        return {}

    def httpx_mounts(self) -> dict | None:
        # httpx accepts (cert, key) tuple via the `cert=` arg on the client,
        # surfaced via mounts so the client builder applies per-strategy.
        return {"cert": (self.cert_path, self.key_path)}


@dataclass
class PassthroughStrategy:
    base_url: str
    header_name: str = "X-Upstream-Authorization"

    async def headers_for(self, request_headers: dict[str, str]) -> dict[str, str]:
        value = request_headers.get(self.header_name)
        if not value:
            raise AuthError(
                f"passthrough strategy requires caller-supplied header: {self.header_name}"
            )
        return {"Authorization": value}

    def httpx_mounts(self) -> dict | None:
        return None


@dataclass
class AuthRegistry:
    by_host: dict[str, AuthStrategy] = field(default_factory=dict)

    def add(self, strategy: AuthStrategy) -> None:
        host = urlparse(strategy.base_url).netloc
        if not host:
            raise AuthError(f"invalid base_url, cannot extract host: {strategy.base_url}")
        self.by_host[host] = strategy

    def resolve_for_uri(self, uri: str) -> AuthStrategy:
        host = urlparse(uri).netloc
        strategy = self.by_host.get(host)
        if strategy is None:
            raise UnknownNodeError(host)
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


# Quieten the import-time unused warning for AuthType.
_ = AuthType
_ = pendulum
