"""Access boundary for a single independently deployed logistics workspace."""
import base64
import binascii
import hmac
import secrets
import time

from fastapi.routing import APIRoute
from starlette.concurrency import run_in_threadpool
from starlette.routing import Match
from starlette.responses import JSONResponse

from .config import settings


def matches(candidate, expected):
    return len(expected) >= 32 and hmac.compare_digest(candidate.encode(), expected.encode())


# Exact method and route-template pairs. Keep integration callbacks and credentials outside this scope.
DEMO_OPERATOR = {
    "GET": frozenset("""
        /v1/models /v1/models/drift /v1/models/evaluation /v1/monitoring/summary
        /v1/approval-backlog /v1/risk-queue /v1/recommendations /v1/events/{event_id}
        /v1/events/{event_id}/outcome /v1/recommendations/{recommendation_id}/reviews
        /v1/recovery/summary /v1/recovery/report /v1/recovery/cases/{rid}
        /v1/recovery/shipments/{event_id}/timeline
        /v1/recovery/incidents /v1/recovery/exposure-groups /v1/recovery/command
        /v1/recovery/command/{event_id}/impact /v1/dispatch/orders /v1/dispatch/changes
        /v1/dispatch/performance /v1/dispatch/support /v1/order-processing/status /v1/automation/impact
        /v1/knowledge/health /v1/scenarios /v1/scenarios/{scenario_id} /v1/twin/network
        /v1/disruptions/recommendations /v1/workflows/{execution_id}
    """.split()),
    "POST": frozenset("""
        /v1/dispatch/orders/{eid}/key /v1/dispatch/orders/{event_id}/investigate /v1/dispatch/support/{ticket_id}/ack
        /v1/recovery/command/{iid} /v1/recovery/handoffs/{iid}/retry
        /v1/scenarios/run /v1/disruptions/recommend
        /v1/disruptions/recommendations/{recommendation_id}/review
        /v1/knowledge/answer /v1/rag/search /v1/chat/alternates
        /v1/recommendations/generate /v1/recommendations/{recommendation_id}/reviews
    """.split()),
    "PUT": frozenset({"/v1/dispatch/orders/{eid}", "/v1/scenarios/selection"}),
}
DEMO_PUBLIC = {
    ("GET", "/v1/workspace"), ("GET", "/health"), ("GET", "/ready"),
    ("POST", "/v1/customer/demo-session"), ("GET", "/v1/customer/orders"),
    ("GET", "/v1/customer/order"), ("POST", "/v1/customer/ask"),
    ("GET", "/v1/customer/support"), ("POST", "/v1/customer/support"),
    # The source adapter verifies its service credential separately from demo browser sessions.
    ("POST", "/v1/dispatch/source-movements"),
}


_DEMO_SESSION_KEY = (settings.demo_session_key if settings.autorax_mode == "competition_demo"
                     and settings.demo_schema else secrets.token_bytes(32))


def issue_operator_session():
    value = f"{int(time.time()) + 8 * 3600}.{secrets.token_hex(16)}"
    return f"{value}.{hmac.digest(_DEMO_SESSION_KEY, value.encode(), 'sha256').hex()}"


def valid_operator_session(token):
    if len(token) > 128:
        return False
    value, _, signature = token.rpartition(".")
    expires, _, _ = value.partition(".")
    return (expires.isascii() and expires.isdecimal() and int(expires) > time.time()
            and hmac.compare_digest(signature.encode(), hmac.digest(_DEMO_SESSION_KEY, value.encode(), "sha256").hex().encode()))


async def demo_access(request, call_next):
    method, path = request.method, request.url.path
    route = next((r for r in request.app.routes if isinstance(r, APIRoute)
                  and r.matches(request.scope)[0] == Match.FULL), None)
    if route is None and method in {"GET", "HEAD"} and not (path == "/v1" or path.startswith("/v1/")):
        if path not in {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}:
            return await call_next(request)
    template = route.path if route else ""
    request.state.demo_operator = template in DEMO_OPERATOR.get(method, ())
    if request.state.demo_operator and not valid_operator_session(request.headers.get("X-Demo-Operator-Session", "")):
        return JSONResponse({"error": {"code": "demo_session", "message": "Reopen the operator portal to start a demo session."}},
                            401, headers={"Cache-Control": "no-store"})
    if not request.state.demo_operator and (method, template) not in DEMO_PUBLIC:
        return JSONResponse({"error": {"code": "demo_scope", "message": "Unavailable in the competition demo."}}, 403)
    if method not in {"GET", "HEAD"}:
        origin = request.headers.get("Origin")
        trusted = {o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip() != "*"}
        trusted.add(str(request.base_url).rstrip("/"))
        if origin and origin.rstrip("/") not in trusted:
            return JSONResponse({"error": {"code": "cross_origin_write", "message": "Cross-origin write denied."}}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def workspace_access(request, call_next):
    if settings.autorax_mode == "competition_demo":
        return await demo_access(request, call_next)
    path = request.url.path
    if request.method == "GET" and path == "/internal/recover-pending":
        return await call_next(request)
    if request.method == "POST" and path == "/v1/workspace/operator-session":
        return await call_next(request)
    if request.method == "POST" and path == "/v1/dispatch/source-movements":
        return await call_next(request)  # scoped authentication is enforced by the endpoint
    if path in {"/track", "/v1/workspace", "/v1/customer/order", "/v1/customer/session", "/v1/customer/orders", "/v1/customer/ask", "/v1/customer/support", "/v1/agent-tools/customer", "/v1/agent-tools/customer/policy", "/v1/agent-tools/operator", "/v1/agent-tools/operator/policy", "/v1/agent-tools/operator/twin"} or path.startswith("/assets/"):
        response = await call_next(request)
        if not path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response
    password = settings.workspace_password
    if (not password and not settings.require_production_config) or request.url.path in {"/health", "/ready"}:
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")
    allowed = False
    if authorization.lower().startswith("bearer "):
        from .operators import authenticated
        allowed = await run_in_threadpool(authenticated, authorization[7:])
    if not settings.require_production_config and authorization.lower().startswith("basic "):
        try:
            credentials = base64.b64decode(authorization[6:], validate=True).decode("utf-8")
        except (binascii.Error, UnicodeError):
            credentials = ""
        user, _, secret = credentials.partition(":")
        allowed = user == "operator" and matches(secret, password)
    service = request.headers.get("X-Admin-Token", "")
    if allowed and request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("Origin")
        allowed_origins = {o.strip().rstrip("/") for o in settings.cors_origins.split(",") if o.strip() and o.strip() != "*"}
        same_origin = not origin or origin.rstrip("/") == str(request.base_url).rstrip("/")
        trusted_origin = bool(origin and origin.rstrip("/") in allowed_origins)
        if (request.headers.get("Sec-Fetch-Site") == "cross-site" and not trusted_origin) or (not same_origin and not trusted_origin):
            return JSONResponse({"error": {"code": "cross_origin_write", "message": "Cross-origin write denied."}}, status_code=403)
    if allowed or matches(service, settings.admin_token):
        return await call_next(request)
    return JSONResponse({"error": {"code": "workspace_auth_required", "message": "Workspace access required."}},
        status_code=401, headers={"WWW-Authenticate": 'Basic realm="AutoraX", charset="UTF-8"',
                                  "Cache-Control": "no-store"})
