"""Loads the YAML files in config/. Every setting you may want to change lives there."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


def _load(name: str):
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass
class Config:
    sources: list[dict]
    categories: list[dict]
    cities: list[dict]
    preferences: dict
    delivery: dict

    @property
    def enabled_sources(self) -> list[dict]:
        return [s for s in self.sources if s.get("enabled", True)]

    def category(self, cid: str) -> dict | None:
        return next((c for c in self.categories if c["id"] == cid), None)


def load_config() -> Config:
    return Config(
        sources=_load("sources.yaml"),
        categories=_load("categories.yaml"),
        cities=_load("cities.yaml"),
        preferences=_load("preferences.yaml"),
        delivery=_load("delivery.yaml"),
    )
