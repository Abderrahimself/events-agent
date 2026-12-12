"""Runs the whole weekly job: collect -> clean -> pick -> page + WhatsApp.

    python -m agent.run                    # full run, delivery mode from config/delivery.yaml
    python -m agent.run --dry-run          # never sends; writes out/whatsapp.txt
    python -m agent.run --source TikiTino  # test one source only, prints what it found
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .adapters import run_source
from .clean import dedupe, normalize
from .config import ROOT, load_config
from .curate import apply_filters, rank
from .deliver import send
from .render import build_page, template_params, whatsapp_text
from .storage import Store

log = logging.getLogger("agent")
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def compute_window(today: date, cfg) -> dict:
    wk = [DAYS.index(d) for d in cfg.delivery.get("weekend", ["Thursday", "Friday", "Saturday", "Sunday"])]
    first, last = wk[0], wk[-1]
    if today.weekday() in wk:
        start = today
    else:
        start = today + timedelta(days=(first - today.weekday()) % 7)
    end = start + timedelta(days=(last - start.weekday()) % 7)
    ahead = max(c.get("look_ahead_days", 11) for c in cfg.categories)
    return {"today": today.isoformat(), "weekend_start": start.isoformat(), "weekend_end": end.isoformat(),
            "until": (today + timedelta(days=ahead)).isoformat()}


def scheduled_slot_is_now(cfg) -> bool:
    """GitHub schedules are in UTC and your timezone may change its clock rules (Morocco did, to plain GMT on 20 Sep 2026)
    (plain GMT since 20 Sep 2026). The workflow runs two slots, 17:00 and 18:00 UTC;
    only the one that lands on send_time in your timezone goes ahead."""
    cron = os.environ.get("SCHEDULE", "")
    if not cron:
        return True
    minute, hour = (int(x) for x in cron.split()[:2])
    tz = ZoneInfo(cfg.delivery.get("timezone", "Africa/Casablanca"))
    now = datetime.now(timezone.utc)
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    local = slot.astimezone(tz)
    want = cfg.delivery.get("send_time", "18:00")
    return local.strftime("%H:%M") == want


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--source")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    cfg = load_config()
    if not scheduled_slot_is_now(cfg):
        log.info("Not the scheduled hour in your timezone for this slot; skipping.")
        return 0

    tz = ZoneInfo(cfg.delivery.get("timezone", "Africa/Casablanca"))
    today = date.fromisoformat(args.today) if args.today else datetime.now(tz).date()
    window = compute_window(today, cfg)
    until = date.fromisoformat(window["until"])
    run_date = today.isoformat()
    log.info("Window: %s", window)

    sources = cfg.enabled_sources
    if args.source:
        sources = [s for s in cfg.sources if s["name"].lower() == args.source.lower()]
        if not sources:
            log.error("No source named %s in config/sources.yaml", args.source)
            return 1

    store = Store()
    events, health = [], []
    for src in sources:
        log.info("Source: %s", src["name"])
        error = ""
        try:
            raw = run_source(src, cfg, today, until)
        except Exception as exc:  # one broken site must not stop the run
            raw, error = [], f"{type(exc).__name__}: {exc}"[:300]
            log.warning("  failed: %s", error)
        cleaned = [e for e in (normalize(r, src["name"], cfg) for r in raw) if e]
        events.extend(cleaned)
        if not args.source:
            store.log_source(run_date, src["name"], len(cleaned), error)
        health.append({"source": src["name"], "events": len(cleaned), "error": error,
                       "flag": bool(error) or (not args.source and store.zero_streak(src["name"]) >= 2)})

    events = dedupe(events)
    events = apply_filters(events, cfg, today)
    log.info("After cleaning and filters: %d events", len(events))

    if args.source:
        for e in events:
            print(f"{e.date} {e.time:>5}  {e.city:<10} {e.category:<7} {e.title}  [{e.venue}]  {e.price}  {e.booking_url}")
        return 0

    new_ids = {e.id for e in events if store.first_seen(e.id) is None}
    events = rank(events, cfg)
    for e in events:
        if e.top_pick and store.already_sent(e.id, run_date):
            e.top_pick = False
    store.save_events(events, run_date)

    site = ROOT / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(build_page(events, cfg, window, health, new_ids), encoding="utf-8")
    (site / ".nojekyll").write_text("")

    page_url = os.environ.get("PAGE_URL") or cfg.delivery.get("page", {}).get("url", "")
    text = whatsapp_text(events, cfg, window, page_url)
    params = template_params(events, cfg, window, page_url)
    wcfg = cfg.delivery.get("whatsapp", {})
    mode = "dry_run" if args.dry_run else wcfg.get("mode", "dry_run")
    status = send(mode, text, params, wcfg)
    if status == "sent":
        store.mark_sent([e.id for e in events if e.top_pick], run_date)

    summary = {"run_date": run_date, "events": len(events), "top_picks": sum(e.top_pick for e in events),
               "delivery": status, "health": health}
    (ROOT / "out" / "run.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    log.info("Done: %s", json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
