#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NEUROSONIC OPEN DATA REGISTRY.

Read-only local registry of free/open data sources harvested from the
Web8kameleon-hub/Kloud ``data_sources`` modules (11 regional modules, 155
country codes). The manifest is a frozen snapshot stored in
``backend/data/open_data_sources.json``; nothing here invents entries or
calls the network.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

_MANIFEST_PATH = (
    Path(__file__).resolve().parent / "backend" / "data" / "open_data_sources.json"
)



def _normalize(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _tokenize(value: str) -> list[str]:
    return [t for t in _normalize(value).split() if len(t) >= 4]


class OpenDataRegistry:
    """Query the frozen manifest of free/open sources (no network calls)."""

    def __init__(self, manifest_path: str | Path | None = None) -> None:
        self.manifest_path = Path(manifest_path) if manifest_path else _MANIFEST_PATH
        payload = self._load()
        self._sources: list[dict[str, Any]] = list(payload.get("sources") or [])
        self._payload = payload
        self._by_category: dict[str, list[dict[str, Any]]] = {}
        self._by_country: dict[str, list[dict[str, Any]]] = {}
        self._index: list[tuple[set[str], dict[str, Any]]] = []
        for source in self._sources:
            self._by_category.setdefault(source["category"], []).append(source)
            self._by_country.setdefault(source["country"], []).append(source)
            tokens = set(_tokenize(source.get("name", "")))
            tokens.update(_tokenize(source.get("description", "")))
            self._index.append((tokens, source))

    def _load(self) -> dict[str, Any]:
        if not self.manifest_path.is_file():
            return {"sources": []}
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"sources": []}
        return data

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def stats(self) -> dict[str, Any]:
        sources = self._sources
        categories: dict[str, int] = {}
        for source in sources:
            categories[source["category"]] = categories.get(source["category"], 0) + 1
        return {
            "total_sources": len(sources),
            "countries": len(self._by_country),
            "categories": len(categories),
            "api_sources": sum(1 for s in sources if s.get("api_available")),
            "top_categories": dict(
                sorted(categories.items(), key=lambda kv: -kv[1])[:12]
            ),
            "top_countries": dict(
                sorted(
                    ((code, len(items)) for code, items in self._by_country.items()),
                    key=lambda kv: -kv[1],
                )[:12]
            ),
            "source_repository": self._payload.get("source_repository"),
            "source_path": self._payload.get("source_path"),
        }

    def categories(self) -> list[str]:
        return sorted(self._by_category)

    def countries(self) -> list[str]:
        return sorted(self._by_country)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def by_category(self, category: str, limit: int = 50) -> list[dict[str, Any]]:
        return self._by_category.get(category.casefold(), [])[:limit]

    def by_country(self, code: str, limit: int = 50) -> list[dict[str, Any]]:
        return self._by_country.get((code or "").upper(), [])[:limit]

    def all_sources(
        self,
        *,
        country: str | None = None,
        category: str | None = None,
        api_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        rows = self._sources
        if country:
            rows = self._by_country.get(country.upper(), [])
        if category:
            wanted = category.casefold()
            rows = [s for s in rows if s.get("category") == wanted]
        if api_only:
            rows = [s for s in rows if s.get("api_available")]
        return rows[offset : offset + max(1, limit)]

    def search(
        self, query: str, *, limit: int = 20, api_only: bool = False
    ) -> list[dict[str, Any]]:
        """Rank sources by token overlap with the query (pure local scoring).

        Only tokens of four or more characters count, and a source must share
        at least half of the query tokens (or an exact name-token match) to be
        returned, so an unrelated query never yields invented matches.
        """
        terms = set(_tokenize(query))
        if not terms:
            return []
        min_overlap = max(1, (len(terms) + 1) // 2)
        scored: list[tuple[int, dict[str, Any]]] = []
        for tokens, source in self._index:
            if api_only and not source.get("api_available"):
                continue
            overlap = len(terms & tokens)
            if overlap < min_overlap:
                continue
            exact = sum(
                1 for term in terms if term in source.get("name", "").casefold()
            )
            scored.append((overlap * 2 + exact, source))
        scored.sort(key=lambda item: (-item[0], item[1].get("name", "")))
        return [source for _, source in scored[:limit]]

    def describe(self) -> dict[str, Any]:
        summary = self.stats()
        return {
            "name": "Neurosonic Open Data Registry",
            "description": (
                "Frozen manifest of free/open data sources from the "
                "Web8kameleon-hub/Kloud data_sources registry."
            ),
            **summary,
        }
