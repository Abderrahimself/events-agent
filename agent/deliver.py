"""Sends the weekly message to WhatsApp. Mode is set in config/delivery.yaml."""
from __future__ import annotations

import logging
import os
from urllib.parse import quote

import requests

from .config import ROOT

log = logging.getLogger(__name__)


def send(mode: str, text: str, params: list[str], wcfg: dict) -> str:
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    (out / "whatsapp.txt").write_text(text, encoding="utf-8")
    if mode == "dry_run":
        log.info("Dry run: message written to out/whatsapp.txt")
        return "dry_run"

    to = os.environ["WHATSAPP_TO"].lstrip("+").replace(" ", "")
    if mode == "callmebot":
        key = os.environ["CALLMEBOT_APIKEY"]
        r = requests.get(f"https://api.callmebot.com/whatsapp.php?phone={to}&text={quote(text)}&apikey={key}", timeout=60)
        r.raise_for_status()
        return "sent"

    token = os.environ["WHATSAPP_TOKEN"]
    phone_id = os.environ["WHATSAPP_PHONE_NUMBER_ID"]
    url = f"https://graph.facebook.com/{wcfg.get('graph_api_version', 'v24.0')}/{phone_id}/messages"
    if mode == "meta_template":
        body = {
            "messaging_product": "whatsapp", "to": to, "type": "template",
            "template": {
                "name": wcfg.get("template_name", "weekly_picks"),
                "language": {"code": wcfg.get("template_language", "en")},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}],
            },
        }
    elif mode == "meta_text":
        body = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text[:4096], "preview_url": True}}
    else:
        raise ValueError(f"Unknown WhatsApp mode: {mode}")
    r = requests.post(url, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"WhatsApp API error {r.status_code}: {r.text[:500]}")
    return "sent"
