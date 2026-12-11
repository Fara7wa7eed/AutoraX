"""OpenAI Chat Completions client (httpx, strict JSON schema) with one bounded repair retry."""
import json
from typing import Callable

import httpx
from pydantic import ValidationError

from ..config import settings
from .schema import Recommendation, strict_json_schema


class LlmFailed(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _client() -> httpx.Client:
    return httpx.Client(timeout=settings.llm_timeout_s)


def chat(messages: list[dict], schema: dict, name: str) -> str:
    body = {"model": settings.llm_model, "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}}
    try:
        with _client() as c:
            r = c.post(f"{settings.openai_base_url.rstrip('/')}/chat/completions", json=body,
                       headers={"Authorization": f"Bearer {settings.openai_api_key}"})
        r.raise_for_status()
        msg = r.json()["choices"][0]["message"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        raise LlmFailed(f"LLM request failed: {type(e).__name__}") from e
    if msg.get("refusal"):
        raise LlmFailed("LLM refused the request")
    return msg.get("content") or ""


def complete(messages: list[dict], *, validate_fn: Callable[[Recommendation], list[str]],
             overrides: dict) -> Recommendation:
    """Fields in `overrides` (generated_by, versions) are set by the server, never trusted from the model."""
    messages = list(messages)
    for attempt in range(2):
        content = chat(messages, strict_json_schema(), "recommendation")
        try:
            rec = Recommendation.model_validate({**json.loads(content), **overrides})
            errors = validate_fn(rec)
        except (json.JSONDecodeError, TypeError) as e:  # TypeError: JSON that is not an object
            errors = [f"invalid JSON object: {e}"]
        except ValidationError as e:
            errors = [f"schema: {'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
        if not errors:
            return rec
        if attempt == 0:
            messages += [{"role": "assistant", "content": content[:4000]},
                         {"role": "user", "content": "Your output was rejected:\n- " + "\n- ".join(errors[:20])
                          + "\nReturn corrected JSON only."}]
    raise LlmFailed("LLM output failed validation twice: " + "; ".join(errors[:5]))
