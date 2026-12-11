"""Optional n8n follow-up after an operational test case has been persisted and scored."""
import json
import logging
from urllib.error import URLError
from urllib.request import Request, urlopen

from .config import settings

log = logging.getLogger("autorax.operational_followup")


def trigger_operational_followup(payload: dict, *, created: bool) -> str:
    """Return webhook acceptance only; the workflow's final outcome is recorded asynchronously."""
    if not created:
        return "already_recorded"
    url = settings.n8n_operational_submission_webhook_url.strip()
    if not url:
        return "not_configured"
    request = Request(url, data=json.dumps({**payload, "execution_performed": False}).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=5) as response:
            if 200 <= response.status < 300:
                return "accepted"
            log.warning("n8n operational follow-up returned HTTP %s", response.status)
    except (URLError, TimeoutError, OSError) as exc:
        log.warning("n8n operational follow-up unavailable: %s", type(exc).__name__)
    return "unavailable"
