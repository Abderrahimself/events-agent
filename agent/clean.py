"""Normalize and dedupe: one clean record per real-world event."""
from __future__ import annotations

from datetime import date

from rapidfuzz import fuzz

from .config import Config
from .models import Event, ExtractedEvent, slug

TICKETING = ["ticket.ma", "Guichet", "TikiTino", "events.ma"]   # preferred for booking links


def normalize(raw: ExtractedEvent, source_name: str, cfg: Config) -> Event | None:
    city_ids = {c["id"] for c in cfg.cities}
    cat_ids = {c["id"] for c in cfg.categories}
    city = raw.city.lower().strip()
    if city not in city_ids:
        for c in cfg.cities:   # Claude may answer with a neighbourhood name
            if any(slug(x) == slug(city) for x in c["includes"]):
                city = c["id"]
                break
    if city not in city_ids:
        return None
    cat = raw.category if raw.category in cat_ids else None
    if cat is None:
        return None
    try:
        date.fromisoformat(raw.date)
    except ValueError:
        return None
    ev = Event(**raw.model_dump(), sources=[source_name])
    ev.city, ev.category = city, cat
    if ev.end_date:
        try:
            date.fromisoformat(ev.end_date)
        except ValueError:
            ev.end_date = None
    return ev.fill_id()


def same_event(a: Event, b: Event) -> bool:
    if a.city != b.city or a.category != b.category:
        return False
    overlap = a.date == b.date or (a.end_date and a.date <= b.date <= a.end_date) or (b.end_date and b.date <= a.date <= b.end_date)
    if not overlap:
        return False
    return fuzz.token_set_ratio(slug(a.title), slug(b.title)) >= 85


def _merge(keep: Event, other: Event) -> Event:
    for s in other.sources:
        if s not in keep.sources:
            keep.sources.append(s)
    if other.booking_url and other.booking_url != keep.booking_url:
        prefer_other = any(t in other.sources[0] for t in TICKETING) and not any(t in keep.sources[0] for t in TICKETING)
        if not keep.booking_url or prefer_other:
            if keep.booking_url:
                keep.other_urls.append(keep.booking_url)
            keep.booking_url = other.booking_url
        elif other.booking_url not in keep.other_urls:
            keep.other_urls.append(other.booking_url)
    for field in ("time", "price", "venue"):
        if not getattr(keep, field) and getattr(other, field):
            setattr(keep, field, getattr(other, field))
    if len(other.description) > len(keep.description):
        keep.description = other.description
    if other.end_date and (not keep.end_date or other.end_date > keep.end_date):
        keep.end_date = other.end_date
    keep.sold_out = keep.sold_out or other.sold_out
    return keep


def dedupe(events: list[Event]) -> list[Event]:
    out: list[Event] = []
    for ev in events:
        match = next((o for o in out if same_event(o, ev)), None)
        if match:
            _merge(match, ev)
        else:
            out.append(ev)
    return out
