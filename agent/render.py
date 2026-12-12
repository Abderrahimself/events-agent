"""Builds the weekly web page and the WhatsApp message."""
from __future__ import annotations

from datetime import date, datetime

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import ROOT, Config
from .models import Event

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html", "j2"]))


def page_title(cfg: Config) -> str:
    names = [c.get("short", c["label"]) for c in cfg.cities]
    joined = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " & " + names[-1]
    return f"What's on in {joined}"


def _short(d: str) -> str:
    return date.fromisoformat(d).strftime("%a %-d %b")


def build_page(events: list[Event], cfg: Config, window: dict, health: list[dict], new_ids: set[str]) -> str:
    data = {
        "today": window["today"],
        "weekend_start": window["weekend_start"],
        "weekend_end": window["weekend_end"],
        "until": window["until"],
        "generated": datetime.now().strftime("%a %-d %b %Y"),
        "categories": [{"id": c["id"], "label": c["label"]} for c in cfg.categories],
        "cities": [{"id": c["id"], "label": c["label"]} for c in cfg.cities],
        "events": [{**e.model_dump(), "is_new": e.id in new_ids} for e in events],
        "health": health,
    }
    title = cfg.delivery.get("page", {}).get("title") or page_title(cfg)
    return env.get_template("page.html.j2").render(title=title, data=data)


def top_picks(events: list[Event], cfg: Config, window: dict) -> list[Event]:
    picks = [e for e in events if e.top_pick]
    order = {c["id"]: i for i, c in enumerate(cfg.categories)}
    return sorted(picks, key=lambda e: (order.get(e.category, 9), -e.score))


def _pick_line(e: Event, cfg: Config) -> str:
    city = next((c.get("short", c["label"]) for c in cfg.cities if c["id"] == e.city), e.city)
    when = _short(e.date) + (f" {e.time}" if e.time and e.time[:1].isdigit() else "")
    bits = [e.title, f"{e.venue}, {city}" if e.venue else city, when]
    if e.price:
        bits.append(e.price)
    return ", ".join(bits)


def whatsapp_text(events: list[Event], cfg: Config, window: dict, url: str) -> str:
    """Full free-text version (CallMeBot, Meta text mode, and the dry-run preview)."""
    lines = [f"*Your picks for {_short(window['weekend_start'])} to {_short(window['weekend_end'])}* ({len(events)} events found)"]
    labels = {c["id"]: c["label"] for c in cfg.categories}
    current = None
    for e in top_picks(events, cfg, window):
        if e.category != current:
            current = e.category
            lines.append(f"\n*{labels.get(current, current)}*")
        lines.append(f"- {_pick_line(e, cfg)}")
        if e.reason:
            lines.append(f"  _{e.reason}_")
    if url:
        lines.append(f"\nFull list: {url}")
    return "\n".join(lines)


def template_params(events: list[Event], cfg: Config, window: dict, url: str) -> list[str]:
    """The 4 one-line values for the approved Meta template (no line breaks allowed)."""
    picks = top_picks(events, cfg, window)[:4]
    joined = " | ".join(_pick_line(e, cfg) for e in picks) or "see the full list"
    if len(joined) > 700:
        joined = joined[:697] + "..."
    return [f"{_short(window['weekend_start'])} to {_short(window['weekend_end'])}", str(len(events)), joined, url or "(page link coming soon)"]
