"""Authenticated loopback gateway for the n8n Cloud CSV and archive workflows."""
import hmac
import re
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, Response

from .config import settings

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
TOKEN_FILE = Path(__file__).resolve().parents[2] / "tmp" / "cloud-tunnel" / "gateway-token.txt"
BACKEND_URL = "http://127.0.0.1:8001"
EXECUTION_PATH = re.compile(r"/v1/workflows/n8n:[0-9]+")
ALLOWED = {
    ("GET", "/v1/order-processing/status"),
    ("POST", "/v1/pipeline/run-batch"),
    ("POST", "/v1/results/archives"),
    ("POST", "/v1/operational-reviews/sync"),
    ("POST", "/v1/operational-reviews/lookup"),
}


@app.api_route("/{route:path}", methods=["GET", "POST", "PUT"])
async def proxy(route: str, request: Request):
    path = f"/{route}"
    if (request.method, path) not in ALLOWED and not (
        request.method == "PUT" and EXECUTION_PATH.fullmatch(path)
    ):
        return Response(status_code=404)
    try:
        expected = TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return Response(status_code=503)
    supplied = request.headers.get("X-Admin-Token", "").encode()
    if len(expected) < 32 or not hmac.compare_digest(supplied, expected.encode()):
        return Response(status_code=401)
    if path == "/v1/pipeline/run-batch" and request.query_params.getlist("cursor") != ["incoming_orders"]:
        return Response(status_code=403)

    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 65536:
            return Response(status_code=413)
    headers = {"X-Admin-Token": settings.admin_token}
    if "content-type" in request.headers:
        headers["Content-Type"] = request.headers["content-type"]
    timeout = 600 if path == "/v1/results/archives" else 120
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            upstream = await client.request(request.method, BACKEND_URL + path,
                params=request.query_params.multi_items(), content=bytes(body), headers=headers)
    except httpx.RequestError:
        return Response(status_code=502)
    return Response(upstream.content, status_code=upstream.status_code,
                    media_type=upstream.headers.get("content-type"))
