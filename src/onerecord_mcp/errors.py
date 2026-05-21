"""Translate raised exceptions into structured tool responses.

Every tool handler wraps its body in `as_tool_response()` so the LLM always
receives a JSON object — never a raw stack trace, never a credential.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from onerecord_mcp.logging_setup import log
from onerecord_mcp.onerecord.auth import AuthError, UnknownNodeError
from onerecord_mcp.onerecord.client import NetworkError, RedactionFailure, UpstreamError
from onerecord_mcp.onerecord.ontology import OntologyError


async def as_tool_response(fn: Callable[[], Awaitable[Any]]) -> dict:
    try:
        result = await fn()
        return {"ok": True, "data": result}
    except UnknownNodeError as e:
        log.warning("confused_deputy_refused", host=str(e))
        return {"ok": False, "error": "unknown_node", "host": str(e)}
    except AuthError as e:
        log.warning("auth_error", reason=str(e))
        return {"ok": False, "error": "auth_error", "hint": str(e)}
    except OntologyError as e:
        return {"ok": False, "error": "ontology", "violations": e.violations}
    except UpstreamError as e:
        # 412 = HTTP precondition_failed (If-Match). NE:ONE uses 422 + body
        # message containing "revision" for stale-PATCH detection.
        if e.status == 412 or (e.status == 422 and "revision" in e.body_excerpt.lower()):
            return {
                "ok": False,
                "error": "stale_revision",
                "hint": "re-read the object then retry",
            }
        return {
            "ok": False,
            "error": "upstream",
            "status": e.status,
            "body_excerpt": e.body_excerpt,
            "hint": e.hint,
        }
    except NetworkError as e:
        return {"ok": False, "error": "network", "reason": str(e)}
    except RedactionFailure:
        return {"ok": False, "error": "redacted"}
    except ValueError as e:
        return {"ok": False, "error": "bad_input", "hint": str(e)}
    except Exception as e:
        log.error("internal_error", error_type=type(e).__name__, exc_info=True)
        return {"ok": False, "error": "internal"}
