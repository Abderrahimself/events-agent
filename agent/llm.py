"""All calls to Claude go through here, so models and settings are in one place."""
from __future__ import annotations

import os

import anthropic

READER_MODEL = os.environ.get("READER_MODEL", "claude-haiku-5-5")   # reads pages, high volume
PICKER_MODEL = os.environ.get("PICKER_MODEL", "claude-opus-5-5")    # ranks events against your tastes

_client = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def parse(model: str, system: str, user: str, schema, effort: str = "low", max_tokens: int = 16000):
    """Ask Claude for JSON matching a Pydantic schema. Returns the parsed object, or None if declined."""
    resp = client().messages.parse(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_format=schema,
        output_config={"effort": effort},
    )
    if resp.stop_reason == "refusal":
        return None, resp.usage
    return resp.parsed_output, resp.usage
