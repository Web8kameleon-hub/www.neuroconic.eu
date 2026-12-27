from __future__ import annotations

from neurosonic_open_data import OpenDataRegistry


def test_registry_loads_real_manifest() -> None:
    registry = OpenDataRegistry()
    stats = registry.stats()

    assert stats["total_sources"] > 3000
    assert stats["countries"] >= 150
    assert stats["categories"] >= 10
    assert stats["source_repository"] == "ws:Web8kameleon-hub/Kloud"


def test_registry_entries_are_real_urls() -> None:
    registry = OpenDataRegistry()
    rows = registry.all_sources(limit=4000)

    assert rows, "manifest must expose sources"
    for row in rows:
        assert row["url"].startswith(("http://", "https://")), row
        assert row["name"].strip(), row
        assert row["category"].strip(), row
        assert row["country"].strip(), row


def test_registry_search_scores_matches_and_never_invents() -> None:
    registry = OpenDataRegistry()

    hits = registry.search("albania statistics", limit=5)
    assert hits, "query should match real sources"
    assert all(isinstance(hit["name"], str) for hit in hits)

    assert registry.search("zzzz-not-a-real-source-name-qqqq", limit=5) == []
    assert registry.search("", limit=5) == []


def test_registry_filters_are_deterministic() -> None:
    registry = OpenDataRegistry()
    albanian = registry.by_country("AL")

    assert albanian, "Albania must have at least one declared source"
    assert all(row["country"] == "AL" for row in albanian)

    api_rows = registry.all_sources(api_only=True, limit=4000)
    assert api_rows
    assert all(row["api_available"] for row in api_rows)
    assert len(api_rows) < len(registry.all_sources(limit=4000))


def test_registry_stats_match_manifest() -> None:
    registry = OpenDataRegistry()
    stats = registry.stats()
    rows = registry.all_sources(limit=4000)

    assert stats["total_sources"] == len(rows)
    assert stats["api_sources"] == sum(1 for row in rows if row["api_available"])
