"""Backend API unit tests for Phase 2 endpoints."""
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from webapp.api.main import IN_SCOPE_RACES, app  # noqa: E402

client = TestClient(app)


def test_list_races():
    r = client.get("/api/races")
    assert r.status_code == 200
    data = r.json()
    ids = [x["id"] for x in data["races"]]
    assert ids == IN_SCOPE_RACES
    assert len(ids) == 12
    for excluded in ("2024_brazil", "2024_britain", "2024_monaco", "2025_canada"):
        assert excluded not in ids
    austin = next(x for x in data["races"] if x["id"] == "2025_austin")
    assert austin["has_replay"] is True
    assert austin["replay_ready"] is True
    assert austin["total_laps"] == 56


def test_race_meta_2025_austin():
    r = client.get("/api/races/2025_austin/meta")
    assert r.status_code == 200
    meta = r.json()
    assert meta["race"] == "2025_austin"
    assert meta["total_laps"] == 56
    assert len(meta["drivers"]) == 20

    by_acr = {d["name_acronym"]: d for d in meta["drivers"]}
    ver = by_acr["VER"]
    assert ver["finished"] is True
    assert ver["retired_lap"] is None
    assert ver["strategy_available"] is True
    assert ver["finish_position"] == 1

    sai = by_acr["SAI"]
    assert sai["finished"] is False
    assert sai["retired_lap"] == 6
    assert sai["strategy_available"] is False
    assert sai["last_valid_sample_ms"] == 509500


def test_race_track_2025_austin():
    r = client.get("/api/races/2025_austin/track")
    assert r.status_code == 200
    body = r.json()
    assert len(body["track"]["polyline"]) >= 80
    assert len(body["track"]["pit_lane"]) >= 10
    assert len(body["track"]["start_finish"]) == 2
    assert set(body["track"]["bounds"]) == {"min_x", "max_x", "min_y", "max_y"}


def test_race_replay_gzip_2025_austin():
    r = client.get("/api/races/2025_austin/replay", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
    payload = r.json()
    assert payload["race"] == "2025_austin"
    assert len(payload["drivers"]) == 20
    for d in payload["drivers"]:
        assert "last_valid_sample_ms" in d
        assert d["last_valid_sample_ms"] == d["samples"][-1][0]


def test_out_of_scope_race_returns_404():
    for bad in ("2024_monaco", "2024_brazil", "2025_canada", "unknown_race"):
        r = client.get(f"/api/races/{bad}/meta")
        assert r.status_code == 404


def test_cors_header_present():
    r = client.get("/api/races", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") in ("*", "http://localhost:5173")
