"""Optional n8n planning handoff after a persisted approval; never performs shipment actions."""
import json
import logging
from urllib.error import URLError
from urllib.request import Request, urlopen

from .config import settings
from .automation_budget import reserve

log = logging.getLogger("autorax.approval_followup")


def trigger_approval_followup(payload: dict) -> str:
    url = settings.n8n_approval_followup_webhook_url.strip()
    if not url:
        return "not_configured"
    if not reserve(2):
        return "unavailable"
    headers = {"Content-Type": "application/json"}
    if settings.n8n_webhook_token:
        headers["X-AutoraX-Webhook-Token"] = settings.n8n_webhook_token
    request = Request(url, data=json.dumps({**payload, "execution_performed": False}).encode(),
                      headers=headers, method="POST")
    try:
        with urlopen(request, timeout=5) as response:
            if 200 <= response.status < 300:
                return "triggered"
            log.warning("n8n approval follow-up returned HTTP %s", response.status)
    except (URLError, TimeoutError, OSError) as exc:
        log.warning("n8n approval follow-up unavailable: %s", type(exc).__name__)
    return "unavailable"
