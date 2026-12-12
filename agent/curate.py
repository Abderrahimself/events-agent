"""Filters by your settings, then asks Claude to rank what is left against your tastes."""
from __future__ import annotations

import json
import logging
import re
from datetime import date, timedelta

from pydantic import BaseModel

from .config import Config
from .llm import PICKER_MODEL, parse
from .models import Event

log = logging.getLogger(__name__)


class Pick(BaseModel):
    id: str
    score: int          # 0 to 10
    reason: str         # max ~12 words, why it suits you
    hide: bool          # true if it matches something you never want


class Picks(BaseModel):
    items: list[Pick]


def _price_amount(price: str) -> float | None:
    m = re.search(r"(\d[\d\s.,]*)", price or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(" ", "").replace(",", ""))
    except ValueError:
        return None


def in_window(ev: Event, cfg: Config, today: date) -> bool:
    cat = cfg.category(ev.category) or {}
    until = today + timedelta(days=cat.get("look_ahead_days", 11))
    start = date.fromisoformat(ev.date)
    end = date.fromisoformat(ev.end_date) if ev.end_date else start
    return end >= today and start <= until


def apply_filters(events: list[Event], cfg: Config, today: date) -> list[Event]:
    prefs = cfg.preferences
    max_price = prefs.get("max_price")
    out = []
    for ev in events:
        if not in_window(ev, cfg, today):
            continue
        if max_price and (p := _price_amount(ev.price)) and p > max_price:
            continue
        out.append(ev)
    return out


PICKER_SYSTEM = """You are a friend who knows {cities} well, choosing events for one person.
Score every event from 0 to 10 for how well it fits their tastes below (10 = must go).
Give a reason of at most 12 words in {language}, addressed to them ("Jazz at Boultek, your kind of night").
Set hide=true only for events matching their never_show list.
Prefer distinctive one-off events over routine ones. Return one item per event id given.

THEIR TASTES:
{prefs}"""


def rank(events: list[Event], cfg: Config) -> list[Event]:
    if not events:
        return events
    compact = [
        {"id": e.id, "title": e.title, "category": e.category, "kind": e.kind, "city": e.city,
         "venue": e.venue, "date": e.date, "time": e.time, "price": e.price, "about": e.description}
        for e in events
    ]
    prefs = {k: cfg.preferences.get(k) for k in ("about_me", "likes", "never_show")}
    system = PICKER_SYSTEM.format(language=cfg.delivery.get("language", "English"), cities=" and ".join(c["label"] for c in cfg.cities), prefs=json.dumps(prefs, ensure_ascii=False, indent=1))
    try:
        result, usage = parse(PICKER_MODEL, system, json.dumps(compact, ensure_ascii=False), Picks,
                              effort="medium", max_tokens=32000)
        log.info("Picker: %s in / %s out tokens", usage.input_tokens, usage.output_tokens)
    except Exception as exc:  # keep the run going; the page still lists everything
        log.warning("Picker failed, showing events unranked: %s", exc)
        return events
    if not result:
        return events
    by_id = {p.id: p for p in result.items}
    kept = []
    for ev in events:
        p = by_id.get(ev.id)
        if p and p.hide:
            continue
        if p:
            ev.score, ev.reason = float(p.score), p.reason
        kept.append(ev)
    n = int(cfg.preferences.get("top_picks_per_category", 3))
    for cat in {e.category for e in kept}:
        best = sorted((e for e in kept if e.category == cat and not e.sold_out), key=lambda e: -e.score)[:n]
        for e in best:
            if e.score >= 6:
                e.top_pick = True
    return kept
