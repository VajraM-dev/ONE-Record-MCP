"""Seed NE:ONE with a fixture shipment (AWB 020-12345678, grossWeight 20 KGM).

Acquires a Keycloak token, POSTs the fixture, writes the resulting URI to
`smoke-reports/seeded-uri.txt` so the smoke driver can read it.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import httpx
import orjson

NEONE_BASE = os.environ.get("NEONE_BASE", "http://localhost:8080")
KC_TOKEN_URL = os.environ.get(
    "KC_TOKEN_URL",
    "http://localhost:8989/realms/neone/protocol/openid-connect/token",
)
KC_CLIENT_ID = os.environ.get("NEONE_CLIENT_ID", "neone-client")
KC_CLIENT_SECRET = os.environ.get(
    "NEONE_CLIENT_SECRET", "lx7ThS5aYggdsMm42BP3wMrVqKm9WpNY"
)
SEED_URI_FILE = Path("smoke-reports/seeded-uri.txt")

FIXTURE = {
    "@context": {"cargo": "https://onerecord.iata.org/ns/cargo#"},
    "@type": "cargo:Shipment",
    "cargo:airWaybill": "020-12345678",
    "cargo:goodsDescription": "Roses",
    "cargo:grossWeight": {
        "@type": "cargo:Value",
        "cargo:numericalValue": {
            "@value": "20",
            "@type": "http://www.w3.org/2001/XMLSchema#decimal",
        },
        "cargo:unit": "KGM",
    },
}


async def fetch_token(client: httpx.AsyncClient) -> str:
    r = await client.post(
        KC_TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": KC_CLIENT_ID,
            "client_secret": KC_CLIENT_SECRET,
        },
    )
    r.raise_for_status()
    return r.json()["access_token"]


async def main() -> None:
    SEED_URI_FILE.parent.mkdir(exist_ok=True)
    async with httpx.AsyncClient(timeout=15.0) as client:
        token = await fetch_token(client)
        r = await client.post(
            f"{NEONE_BASE}/logistics-objects",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/ld+json",
            },
            content=orjson.dumps(FIXTURE),
        )
    print(f"status={r.status_code}")
    if r.status_code == 201:
        location = r.headers.get("Location") or r.headers.get("location")
        if not location:
            raise SystemExit("NE:ONE returned 201 with no Location header")
        # NE:ONE issues canonical URIs with host=localhost:8080 (its
        # LO_ID_CONFIG_HOST). Keep them as-is — MCP rewrites outbound HTTP
        # to ne-one-server via OUTBOUND_HOST_REWRITES while still matching
        # bodies against the canonical localhost form.
        SEED_URI_FILE.write_text(location, encoding="utf-8")
        print(f"seeded_uri={location}")
        print(f"wrote {SEED_URI_FILE}")
    else:
        print(r.text[:500])
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
