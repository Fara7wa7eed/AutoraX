"""Access boundary for a single independently deployed logistics workspace."""
import base64
import binascii
import hmac

from starlette.responses import JSONResponse

from .config import settings


def matches(candidate, expected):
    return len(expected) >= 32 and hmac.compare_digest(candidate.encode(), expected.encode())


async def workspace_access(request, call_next):
    path = request.url.path
    if path in {"/welcome", "/queue/benchmark", "/v1/risk-queue/dataco-sample"} and request.method in {"GET", "HEAD"}:
        return await call_next(request)
    if path in {"/track", "/v1/customer/order", "/v1/customer/session", "/v1/customer/orders", "/v1/customer/ask", "/v1/customer/support", "/v1/agent-tools/customer", "/v1/agent-tools/customer/policy", "/v1/agent-tools/operator", "/v1/agent-tools/operator/policy", "/v1/agent-tools/operator/twin"} or path.startswith("/assets/"):
        response = await call_next(request)
        if not path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response
    password = settings.workspace_password
    if not password or request.url.path in {"/health", "/ready"}:
        return await call_next(request)

    authorization = request.headers.get("Authorization", "")
    allowed = False
    if authorization.lower().startswith("basic "):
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
