from datetime import date
from types import SimpleNamespace

import pytest

from agent import adapters, curate, run as runmod, storage
from agent.clean import dedupe, normalize
from agent.config import load_config
from agent.fetch import html_to_text
from agent.models import ExtractedEvent, PageEvents

CFG = load_config()
USAGE = SimpleNamespace(input_tokens=1, output_tokens=1)


def ev(**kw):
    base = dict(title="YVZID live", category="culture", kind="Concert", city="rabat", venue="Downstage",
                date="2026-12-18", time="21:00", description="Rap concert", price="150 MAD",
                booking_url="https://tikitino.ma/en/events/yvzid")
    base.update(kw)
    return ExtractedEvent(**base)


def test_window_from_wednesday():
    w = runmod.compute_window(date(2026, 12, 16), CFG)
    assert w["weekend_start"] == "2026-12-17" and w["weekend_end"] == "2026-12-20"
    assert w["until"] == "2026-12-30"


def test_window_on_saturday():
    w = runmod.compute_window(date(2026, 12, 19), CFG)
    assert w["weekend_start"] == "2026-12-19" and w["weekend_end"] == "2026-12-20"


def test_scheduled_slot(monkeypatch):
    # Morocco is on plain GMT since 20 Sep 2026, so only the 18:00 UTC slot is 18:00 local.
    monkeypatch.setenv("SCHEDULE", "0 18 * * 3")
    assert runmod.scheduled_slot_is_now(CFG)
    monkeypatch.setenv("SCHEDULE", "0 17 * * 3")
    assert not runmod.scheduled_slot_is_now(CFG)


def test_normalize_maps_neighbourhood_and_drops_other_city():
    assert normalize(ev(city="Salé"), "X", CFG).city == "rabat"
    assert normalize(ev(city="other"), "X", CFG) is None
    assert normalize(ev(date="soon"), "X", CFG) is None


def test_dedupe_merges_and_prefers_ticketing_link():
    a = normalize(ev(title="YVZID", booking_url="https://scoop/yvzid", price=""), "Scoop Empire", CFG)
    b = normalize(ev(title="YVZID Live at Downstage", booking_url="https://tikitino.ma/y"), "TikiTino", CFG)
    out = dedupe([a, b])
    assert len(out) == 1
    assert out[0].booking_url == "https://tikitino.ma/y" and out[0].price == "150 MAD"
    assert out[0].sources == ["Scoop Empire", "TikiTino"]


def test_html_to_text_keeps_links_and_jsonld():
    html = """<html><body><nav>menu</nav><a href="/e/1">Gnawa night</a>
    <script type="application/ld+json">{"@type":"Event","name":"Gnawa night"}</script></body></html>"""
    t = html_to_text(html, "https://site.ma/list")
    assert "[Gnawa night](https://site.ma/e/1)" in t and "STRUCTURED DATA" in t and "menu" not in t


def test_full_run_dry(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(runmod, "Store", lambda: storage.Store(tmp_path / "t.db"))
    monkeypatch.setattr(runmod, "ROOT", tmp_path)
    import agent.deliver as deliver
    monkeypatch.setattr(deliver, "ROOT", tmp_path)
    monkeypatch.setattr(adapters, "fetch_text", lambda url: "page")

    def fake_parse(model, system, user, schema, **kw):
        if schema is PageEvents:
            if "tikitino" in user:
                return PageEvents(events=[ev(), ev(title="Tech founders meetup", category="tech", kind="Meetup",
                                                    city="casablanca", venue="Technopark", date="2026-12-22")]), USAGE
            if "pathe" in user:
                return PageEvents(events=[ev(title="Dune: Part Three", category="cinema", kind="Film", city="casablanca",
                                             venue="Pathe Californie", end_date="2026-12-24")]), USAGE
            return PageEvents(events=[]), USAGE
        items = [curate.Pick(id=e["id"], score=8, reason="Right up your street", hide=False)
                 for e in __import__("json").loads(user)]
        return curate.Picks(items=items), USAGE

    monkeypatch.setattr(adapters, "parse", fake_parse)
    monkeypatch.setattr(curate, "parse", fake_parse)
    assert runmod.main(["--dry-run", "--today", "2026-12-16"]) == 0
    page = (tmp_path / "site" / "index.html").read_text()
    assert "YVZID live" in page and "Dune: Part Three" in page and "Tech founders meetup" in page
    msg = (tmp_path / "out" / "whatsapp.txt").read_text()
    assert "YVZID live, Downstage, Rabat, Fri 18 Dec 21:00, 150 MAD" in msg
    assert "*Tech*" in msg
