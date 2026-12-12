"""Source adapters: each kind knows how to turn one source into a list of events.

To add a new kind (an API, a social network...), write a function with the same
shape as page_reader and register it in ADAPTERS.
"""
from __future__ import annotations

import logging
from datetime import date

from .config import Config
from .fetch import fetch_text
from .llm import READER_MODEL, parse
from .models import ExtractedEvent, PageEvents

log = logging.getLogger(__name__)

READER_SYSTEM = """You read event listing pages and extract every upcoming event in the cities below.
Rules:
- Only events that take place on or after {today} and on or before {until}.
- Use the city ids below. Events in any other city get city "other". Online-only events get "other".
- Use the category ids below; pick the closest one.
- Dates as YYYY-MM-DD. If the page shows a day and month but no year, choose the year that makes the date upcoming.
- A film showing over several days is one event: date = first day in the window, end_date = last day.
- booking_url must be a link that appears on the page (absolute URL). Never invent links, prices or times; use '' when not shown.
- description: one short neutral sentence in {language}.
- price: as written, with the currency (e.g. '150 MAD', 'From 25 EUR', 'Free').
- If the page has no events, return an empty list.

Cities:
{cities}

Categories:
{categories}"""


def _reader_system(cfg: Config, today: date, until: date) -> str:
    cities = "\n".join(f"- {c['id']}: {', '.join(c['includes'])} ({c.get('country', '')})" for c in cfg.cities)
    cats = "\n".join(f"- {c['id']}: {c['describe']}" for c in cfg.categories)
    language = cfg.delivery.get("language", "English")
    return READER_SYSTEM.format(today=today.isoformat(), until=until.isoformat(), cities=cities, categories=cats, language=language)


def page_reader(source: dict, cfg: Config, today: date, until: date) -> list[ExtractedEvent]:
    system = _reader_system(cfg, today, until)
    found: list[ExtractedEvent] = []
    for url in source["urls"]:
        text = fetch_text(url)
        hint = f"Source: {source['name']} ({url}). Usually lists: {', '.join(source.get('categories', []))}."
        result, usage = parse(READER_MODEL, system, f"{hint}\n\nPAGE CONTENT:\n{text}", PageEvents, effort="low")
        n = len(result.events) if result else 0
        log.info("  %s: %d events (%s in / %s out tokens)", url, n, usage.input_tokens, usage.output_tokens)
        if result:
            found.extend(result.events)
    return found


ADAPTERS = {
    "page_reader": page_reader,
}


def run_source(source: dict, cfg: Config, today: date, until: date) -> list[ExtractedEvent]:
    kind = source.get("kind", "page_reader")
    if kind not in ADAPTERS:
        raise ValueError(f"Unknown adapter kind '{kind}' for source {source['name']}")
    return ADAPTERS[kind](source, cfg, today, until)
