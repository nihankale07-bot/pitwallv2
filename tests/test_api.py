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


def test_strategy_recommend_and_simulate_2025_austin():
    import time

    r = client.post("/api/strategy/recommend", json={"race": "2025_austin", "driver": "VER", "lap": 25})
    assert r.status_code == 200
    job_id = r.json()["job_id"]

    job = None
    for _ in range(120):
        jr = client.get(f"/api/jobs/{job_id}")
        assert jr.status_code == 200
        job = jr.json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.25)
    assert job is not None and job["status"] == "done", job
    res = job["result"]
    assert len(res["options"]) == 5
    assert res["options"][0]["id"] == "lap 27 SOFT, sooner if SC/VSC"
    assert res["real_team_call"]["stops"] == [{"lap": 33, "compound": "SOFT"}]

    # Simulate top option
    sr = client.post(
        "/api/strategy/simulate",
        json={"race": "2025_austin", "driver": "VER", "lap": 25, "option": res["options"][0]["id"]},
    )
    assert sr.status_code == 200
    sim = sr.json()
    assert sim["last_lap"] == 56
    assert len(sim["laps"]) == 31
    assert sim["pit_laps"] == [27]
    assert sim["winner"] is not None
    assert len(sim["projected_classification"]) == 20


def test_strategy_error_retired_driver():
    r = client.post("/api/strategy/simulate", json={"race": "2025_austin", "driver": "SAI", "lap": 25, "option": "stay out"})
    assert r.status_code == 400
    assert "Strategy not available" in r.json()["detail"]


def test_strategy_error_pit_on_decision_lap():
    import time

    r = client.post("/api/strategy/recommend", json={"race": "2024_bahrain", "driver": "SAI", "lap": 35})
    assert r.status_code == 200
    job_id = r.json()["job_id"]
    for _ in range(40):
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert j["status"] == "error"
    assert j["error"] == "This driver pits on this lap. Pause on a different lap to get a recommendation."

    sr = client.post("/api/strategy/simulate", json={"race": "2024_bahrain", "driver": "SAI", "lap": 35, "option": "stay out"})
    assert sr.status_code == 400
    assert sr.json()["detail"] == "This driver pits on this lap. Pause on a different lap to get a recommendation."


def test_classified_lapped_finishers_monza_and_japan():
    monza = client.get("/api/races/2023_monza/meta").json()
    by_acr = {d["name_acronym"]: d for d in monza["drivers"]}
    for acr in ("BOT", "PIA", "LAW", "SAR", "ZHO", "GAS", "STR"):
        assert by_acr[acr]["finished"] is True
        assert by_acr[acr]["strategy_available"] is True
    assert by_acr["OCO"]["finished"] is False
    assert by_acr["OCO"]["strategy_available"] is False
    assert by_acr["TSU"]["finished"] is False
    assert by_acr["TSU"]["strategy_available"] is False
    assert sum(1 for d in monza["drivers"] if d["strategy_available"]) == 18

    japan = client.get("/api/races/2023_japan/meta").json()
    assert sum(1 for d in japan["drivers"] if d["strategy_available"]) == 15

    # retired_lap never exceeds total_laps across all ready races
    for r in client.get("/api/races").json()["races"]:
        if not r["replay_ready"]:
            continue
        m = client.get(f"/api/races/{r['id']}/meta").json()
        for d in m["drivers"]:
            if d["retired_lap"] is not None:
                assert d["retired_lap"] <= m["total_laps"]
