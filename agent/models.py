"""The one shared event format every part of the agent uses."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Optional

from pydantic import BaseModel, Field


class ExtractedEvent(BaseModel):
    """What Claude returns for each event it reads off a page."""

    title: str
    category: str = Field(description="One of the category ids given in the instructions")
    kind: str = Field(description="Short type, e.g. Concert, Comedy, Theatre, Party, Exhibition, Festival, Film, Screening, Talk, Meetup, Conference, Workshop, Market, Football, Family")
    city: str = Field(description="City id from the instructions, or 'other'")
    venue: str
    date: str = Field(description="Start date as YYYY-MM-DD")
    end_date: Optional[str] = Field(default=None, description="Last date as YYYY-MM-DD for multi-day events, else null")
    time: str = Field(description="Start time as HH:MM, or a short word like 'All day', or '' if not listed")
    description: str = Field(description="One short sentence, max 20 words")
    price: str = Field(description="Price with currency as listed, e.g. '150 MAD', 'Free', or '' if not listed")
    booking_url: str = Field(description="Absolute link to the event or ticket page, or '' if none")
    sold_out: bool = False


class PageEvents(BaseModel):
    events: list[ExtractedEvent]


class Event(ExtractedEvent):
    """An event after cleaning, with where it came from and what the picker said."""

    id: str = ""
    sources: list[str] = []
    other_urls: list[str] = []
    score: float = 0.0
    reason: str = ""
    top_pick: bool = False

    def fill_id(self) -> "Event":
        self.id = event_id(self.title, self.date, self.city)
        return self


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def event_id(title: str, date: str, city: str) -> str:
    return hashlib.sha1(f"{slug(title)}|{date}|{city}".encode()).hexdigest()[:12]
