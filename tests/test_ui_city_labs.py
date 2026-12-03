import io
import json
from urllib.error import URLError

from fastapi.testclient import TestClient

import backend.main as backend_main


def test_city_labs_reads_canonical_registry_without_inventing_status(monkeypatch):
    snapshot = {"laboratories": [
        {
            "lab_id": "Elbasan_AI",
            "name": "Elbasan AI Lab",
            "city": "Elbasan",
            "country": "Albania",
            "function": "Artificial Intelligence & Machine Learning",
            "status": "healthy",
            "analysis_ready": False,
            "service": "an internal address",
        },
        {
            "lab_id": "Vienna_Neuroscience",
            "name": "Vienna Neuroscience Lab",
            "city": "Vienna",
            "country": "Austria",
            "function": "Neuroscience & Brain Research",
        },
    ]}

    def open_snapshot(request, timeout):
        assert request.full_url == backend_main._CITY_LABS_SNAPSHOT_URL
        assert timeout == 6
        return io.BytesIO(json.dumps(snapshot).encode())

    monkeypatch.setattr(backend_main, "urlopen", open_snapshot)
    response = TestClient(backend_main.app).get("/api/ui/city-labs")
    assert response.status_code == 200
    labs = response.json()["laboratories"]
    assert labs[0]["status"] == "healthy"
    assert "service" not in labs[0]
    assert labs[0]["analysis_ready"] is False
    assert labs[1]["status"] == "unverified"


def test_city_labs_outage_does_not_return_a_simulated_list(monkeypatch):
    def failed_request(*args, **kwargs):
        raise URLError("unavailable")

    monkeypatch.setattr(backend_main, "urlopen", failed_request)
    response = TestClient(backend_main.app).get("/api/ui/city-labs")
    assert response.status_code == 502
    assert response.json() == {"detail": "City Labs registry unavailable"}
