"""Thin httpx async wrapper. Handles per-node config, retry, redaction.

Retry policy:
  - GET/HEAD: 3x exp backoff on 5xx + network
  - POST/PATCH: retry on 5xx + network, NEVER on 4xx
  - Honor Retry-After header
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from urllib.parse import urlparse, urlunparse

import httpx
import orjson

from onerecord_mcp.config import NodeConfig
from onerecord_mcp.logging_setup import log
from onerecord_mcp.onerecord.auth import AuthRegistry, host_of

REDACT_HEADERS = {"authorization", "cookie", "set-cookie", "x-upstream-authorization"}
MAX_BODY_EXCERPT = 2048
RETRY_MAX_ATTEMPTS = 3
RETRY_BASE_DELAY = 0.5  # seconds
JSONLD = "application/ld+json"


class UpstreamError(RuntimeError):
    def __init__(self, status: int, body_excerpt: str, hint: str = "") -> None:
        super().__init__(f"upstream {status}: {hint}")
        self.status = status
        self.body_excerpt = body_excerpt
        self.hint = hint


class NetworkError(RuntimeError):
    pass


class RedactionFailure(RuntimeError):
    pass


@dataclass
class OneRecordClient:
    registry: AuthRegistry
    nodes_by_host: dict[str, NodeConfig]
    known_creds: list[str]
    # Optional host:port → host:port rewrites applied to OUTBOUND request URLs
    # only. Lets the registry hold the canonical host (the one NE:ONE bakes
    # into URIs) while routing TCP to a different reachable address. Body
    # content keeps the original canonical URI.
    outbound_host_rewrites: dict[str, str] = field(default_factory=dict)

    async def get(self, uri: str, *, request_headers: dict[str, str] | None = None) -> dict:
        return await self._request("GET", uri, request_headers=request_headers)

    async def head(self, uri: str, *, request_headers: dict[str, str] | None = None) -> dict:
        return await self._request("HEAD", uri, request_headers=request_headers)

    async def post(
        self,
        uri: str,
        body: dict,
        *,
        request_headers: dict[str, str] | None = None,
    ) -> dict:
        return await self._request("POST", uri, body=body, request_headers=request_headers)

    async def patch(
        self,
        uri: str,
        body: dict,
        *,
        if_match: str | None = None,
        request_headers: dict[str, str] | None = None,
    ) -> dict:
        extra = {"If-Match": if_match} if if_match else {}
        return await self._request(
            "PATCH",
            uri,
            body=body,
            extra_headers=extra,
            request_headers=request_headers,
        )

    async def _request(
        self,
        method: str,
        uri: str,
        *,
        body: dict | None = None,
        extra_headers: dict[str, str] | None = None,
        request_headers: dict[str, str] | None = None,
    ) -> dict:
        request_headers = request_headers or {}
        strategy = self.registry.resolve_for_uri(uri)  # raises UnknownNodeError
        host = host_of(strategy.base_url)
        node = self.nodes_by_host[host]
        outbound_uri = self._rewrite_outbound(uri)

        auth_headers = await strategy.headers_for(request_headers)
        headers = {
            "Accept": JSONLD,
            "Content-Type": JSONLD,
            **auth_headers,
            **(extra_headers or {}),
        }

        client_kwargs = strategy.httpx_client_kwargs() or {}
        timeout = httpx.Timeout(
            connect=node.connect_timeout_seconds,
            read=node.read_timeout_seconds,
            write=node.read_timeout_seconds,
            pool=node.read_timeout_seconds,
        )

        last_exc: Exception | None = None
        for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=timeout,
                    http2=True,
                    **client_kwargs,
                ) as client:
                    if body is not None:
                        r = await client.request(
                            method, outbound_uri, headers=headers, content=orjson.dumps(body)
                        )
                    else:
                        r = await client.request(method, outbound_uri, headers=headers)

                if r.status_code >= 500:
                    last_exc = UpstreamError(r.status_code, _body_excerpt(r), hint="upstream_5xx")
                    await _backoff(attempt, r)
                    continue

                if r.status_code >= 400:
                    raise UpstreamError(r.status_code, _body_excerpt(r), hint=_hint(r.status_code))

                payload = _parse_payload(r)
                return self._redact(payload)
            except httpx.HTTPError as exc:
                last_exc = NetworkError(str(exc))
                await _backoff(attempt, response=None)
        assert last_exc is not None
        raise last_exc

    def _redact(self, payload: dict) -> dict:
        # Strip sensitive headers if the payload happens to be a header dict (HEAD).
        if any(k.lower() in REDACT_HEADERS for k in payload.get("_headers", {})):
            payload["_headers"] = {
                k: v for k, v in payload["_headers"].items() if k.lower() not in REDACT_HEADERS
            }
        # Substring scan against known creds.
        rendered = orjson.dumps(payload).decode()
        for cred in self.known_creds:
            if cred and cred in rendered:
                log.error("redaction_drop", reason="cred_substring_in_response")
                raise RedactionFailure("response contained credential substring")
        return payload

    def _rewrite_outbound(self, uri: str) -> str:
        if not self.outbound_host_rewrites:
            return uri
        parsed = urlparse(uri)
        replacement = self.outbound_host_rewrites.get(parsed.netloc)
        if not replacement:
            return uri
        return urlunparse(parsed._replace(netloc=replacement))


def _hint(status: int) -> str:
    return {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        412: "precondition_failed",
    }.get(status, "upstream_4xx")


def _body_excerpt(response: httpx.Response) -> str:
    text = response.text or ""
    return text[:MAX_BODY_EXCERPT]


def _parse_payload(response: httpx.Response) -> dict:
    if response.request.method == "HEAD":
        return {
            "_headers": dict(response.headers),
            "_status": response.status_code,
        }
    if not response.content:
        return {"_status": response.status_code, "_headers": dict(response.headers)}
    try:
        body = orjson.loads(response.content)
    except orjson.JSONDecodeError:
        body = response.text
    return {
        "_status": response.status_code,
        "_headers": dict(response.headers),
        "body": body,
    }


async def _backoff(attempt: int, response: httpx.Response | None) -> None:
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                await asyncio.sleep(float(retry_after))
                return
            except ValueError:
                pass
    delay = RETRY_BASE_DELAY * (2 ** (attempt - 1)) + random.random() * 0.25
    await asyncio.sleep(delay)
