"""Downloads a page and turns it into compact text that Claude can read cheaply.

Links are kept inline as [text](url) so Claude can give each event its booking link.
Structured data (JSON-LD) that many ticket sites embed is kept too.
"""
from __future__ import annotations

import json
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; EventsAgentBot/1.0; weekly personal digest)"
MAX_CHARS = 60_000


def fetch_html(url: str, timeout: int = 30) -> str:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "fr,en;q=0.8"}, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return resp.text


def html_to_text(html: str, base_url: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    ld_blocks = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            ld_blocks.append(json.dumps(json.loads(tag.string or ""), ensure_ascii=False))
        except (ValueError, TypeError):
            continue

    for tag in soup(["script", "style", "noscript", "svg", "iframe", "form", "header", "footer", "nav"]):
        tag.decompose()

    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"])
        label = a.get_text(" ", strip=True)
        if href.startswith("http") and label:
            a.replace_with(f" [{label}]({href}) ")
        elif href.startswith("http"):
            a.replace_with(f" ({href}) ")

    for img in soup.find_all("img"):
        alt = img.get("alt")
        img.replace_with(f" {alt} " if alt else " ")

    lines = [ln.strip() for ln in soup.get_text("\n").splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    if ld_blocks:
        text += "\n\nSTRUCTURED DATA:\n" + "\n".join(ld_blocks)
    return text[:MAX_CHARS]


def fetch_text(url: str) -> str:
    return html_to_text(fetch_html(url), url)
