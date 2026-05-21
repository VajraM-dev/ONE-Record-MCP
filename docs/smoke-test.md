# Smoke Test Procedure

Run after `docker compose up`, once every service is `healthy`. The driver
(`scripts/run_smoke.py`) executes all 13 scenarios and writes a report to
`smoke-reports/YYYY-MM-DD-HHMM.md`.

## Pre-flight

1. `docker compose -f docker/compose.yml up -d`
2. `docker compose -f docker/compose.yml ps` — all services `healthy`.
3. `curl http://localhost:8080/health` → 200.
4. `python scripts/seed_neone.py` — inserts the fixture shipment.

## Scenarios

| # | Scenario | Expected |
| - | -------- | -------- |
| 1 | discover_server vs NE:ONE | capabilities payload, version present |
| 2 | get_logistics_object on seeded URI | @type=Shipment, grossWeight=20 |
| 3 | get_audit_trail on seeded URI | at least one entry |
| 4 | check_object_metadata (HEAD) | revision header, latency < 200 ms |
| 5 | search_shipment("020-12345678") | resolves to seeded URI |
| 6 | create_logistics_object Piece | 201 + new URI |
| 7 | update_logistics_object grossWeight 20→25 | 200 + new revision; re-read confirms 25 |
| 8 | stale revision | stale_revision error after external bump |
| 9 | ontology block on bad create | ontology_error; no upstream_request log line for that request_id |
| 10 | confused-deputy | unknown_node refusal; no outbound call |
| 11 | auth strategies loop (5) | swap node config to each strategy and re-run scenario 2 |
| 12 | Redis token cache | oauth2 mode: 2 reads → 1 token endpoint hit |
| 13 | process restart statelessness | docker compose restart mcp; re-read works; nothing persisted |

## Failure protocol

On any FAIL: stop, capture mcp + neone + redis logs into the report, no auto-fix.

## Report

Written to `smoke-reports/YYYY-MM-DD-HHMM.md`. Includes stack image tags,
per-scenario PASS/FAIL + timing, raw tool I/O snippets, and any logs on failure.
