"""Seed NE:ONE with a fixture shipment (AWB 020-12345678, grossWeight 20 KGM).

Run before the smoke driver. Idempotent — safe to re-run.
"""

from __future__ import annotations

import asyncio

import httpx
import orjson

NEONE_BASE = "http://localhost:8080"

FIXTURE = {
    "@context": {"cargo": "https://onerecord.iata.org/ns/cargo#"},
    "@type": "cargo:Shipment",
    "cargo:airWaybill": "020-12345678",
    "cargo:grossWeight": {
        "@type": "cargo:Value",
        "cargo:numericalValue": {
            "@value": "20",
            "@type": "http://www.w3.org/2001/XMLSchema#decimal",
        },
        "cargo:unit": "KGM",
    },
}


async def main() -> None:
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{NEONE_BASE}/logistics-objects",
            headers={"Content-Type": "application/ld+json"},
            content=orjson.dumps(FIXTURE),
        )
    print(r.status_code, r.text[:500])


if __name__ == "__main__":
    asyncio.run(main())
