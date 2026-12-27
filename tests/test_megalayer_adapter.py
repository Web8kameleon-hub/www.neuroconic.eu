from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import backend.main as backend_main
from neurosonic_megalayer_adapter import CanonicalMegaLayerAdapter


def test_megalayer_status_reports_declared_and_runtime_evidence(monkeypatch) -> None:
    adapter = CanonicalMegaLayerAdapter(base_url="http://megalayer:8040")

    def request_json(path, payload=None):
        if path == "/health":
            return {"status": "ok", "service": "ocean-core-mega-layer"}
        return {
            "status": "healthy",
            "service": "ocean-core-mega-layer",
            "declared_capacity": {
                "theoretical_state_space": 14_016_000_000,
                "measured_execution": False,
            },
            "runtime": {"process_requests": 0},
        }

    monkeypatch.setattr(adapter, "_request_json", request_json)

    result = adapter.status()

    assert result["available"] is True
    assert (
        result["source"]["runtime"]["declared_capacity"]["theoretical_state_space"]
        == 14_016_000_000
    )
    assert result["source"]["runtime"]["declared_capacity"]["measured_execution"] is False


def test_megalayer_status_does_not_upgrade_degraded_health(monkeypatch) -> None:
    adapter = CanonicalMegaLayerAdapter(base_url="http://megalayer:8040")
    monkeypatch.setattr(
        adapter,
        "_request_json",
        lambda path, payload=None: {"status": "degraded"} if path == "/health"
        else {"status": "running"},
    )

    assert adapter.status()["available"] is False


def test_megalayer_process_normalizes_and_bounds_payload(monkeypatch) -> None:
    adapter = CanonicalMegaLayerAdapter(base_url="http://megalayer:8040")
    captured = {}

    def request_json(path, payload=None):
        captured["path"] = path
        captured["payload"] = payload
        return {"measurement_kind": "EXECUTED_LATTICE_MEASUREMENT"}

    monkeypatch.setattr(adapter, "_request_json", request_json)
    result = adapter.process(
        {
            "query": "  benchmark this query  ",
            "include_vectors": 1,
            "include_summary": False,
        }
    )

    assert captured == {
        "path": "/process",
        "payload": {"query": "benchmark this query"},
    }
    assert result["measurement_kind"] == "EXECUTED_LATTICE_MEASUREMENT"


def test_megalayer_request_rejects_blank_and_oversized_queries() -> None:
    with pytest.raises(ValidationError):
        backend_main.MegaLayerProcessRequest(query="   ")
    with pytest.raises(ValidationError):
        backend_main.MegaLayerProcessRequest(query="x" * 10_001)


def test_megalayer_api_maps_runtime_failure_to_503(monkeypatch) -> None:
    from neurosonic_megalayer_adapter import MegaLayerAdapterError

    monkeypatch.setattr(
        backend_main.megalayer_adapter,
        "process",
        lambda payload: (_ for _ in ()).throw(
            MegaLayerAdapterError("canonical MegaLayer unavailable")
        ),
    )

    response = TestClient(backend_main.app).post(
        "/api/megalayer/process", json={"query": "test"}
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "canonical MegaLayer unavailable"


def test_megalayer_api_preserves_no_fake_measurement_contract(monkeypatch) -> None:
    monkeypatch.setattr(
        backend_main.megalayer_adapter,
        "process",
        lambda payload: {
            "measurement_kind": "DECLARED_CAPACITY",
            "execution_trace": [],
            "combinations_used": None,
            "dimension_product": 14_016_000_000,
        },
    )

    response = TestClient(backend_main.app).post(
        "/api/megalayer/process",
        json={"query": "test", "include_summary": True},
    )

    assert response.status_code == 200
    assert response.json()["measurement_kind"] == "DECLARED_CAPACITY"
    assert response.json()["combinations_used"] is None
