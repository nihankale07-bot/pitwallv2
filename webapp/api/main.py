"""FastAPI backend for PITWALL web UI."""
import functools
import gzip
import json
import math
import sys
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pitwall.clean import PROCESSED_DIR  # noqa: E402
from pitwall.ingest import load_race_config  # noqa: E402
from pitwall.pace_model import MIN_LAPS_PER_DRIVER  # noqa: E402
from pitwall.replay import RaceData, track_status  # noqa: E402
from webapp.api.strategy import get_job, run_strategy_simulation, start_recommend_job  # noqa: E402

REPLAY_DIR = PROCESSED_DIR / "replay"
UI_DIST_DIR = ROOT / "webapp" / "ui" / "dist"

IN_SCOPE_RACES = [
    "2024_bahrain",
    "2023_monza",
    "2023_abudhabi",
    "2024_spain",
    "2023_singapore",
    "2023_japan",
    "2023_austria",
    "2024_imola",
    "2025_austin",
    "2023_hungary",
    "2025_brazil",
    "2024_austin",
]

RACE_DISPLAY = {
    "2024_bahrain": {"circuit": "Bahrain International Circuit", "country": "Bahrain"},
    "2023_monza": {"circuit": "Autodromo Nazionale Monza", "country": "Italy"},
    "2023_abudhabi": {"circuit": "Yas Marina Circuit", "country": "Abu Dhabi"},
    "2024_spain": {"circuit": "Circuit de Barcelona-Catalunya", "country": "Spain"},
    "2023_singapore": {"circuit": "Marina Bay Street Circuit", "country": "Singapore"},
    "2023_japan": {"circuit": "Suzuka International Racing Course", "country": "Japan"},
    "2023_austria": {"circuit": "Red Bull Ring", "country": "Austria"},
    "2024_imola": {"circuit": "Autodromo Enzo e Dino Ferrari", "country": "Imola"},
    "2025_austin": {"circuit": "Circuit of the Americas", "country": "USA"},
    "2023_hungary": {"circuit": "Hungaroring", "country": "Hungary"},
    "2025_brazil": {"circuit": "Interlagos", "country": "Brazil"},
    "2024_austin": {"circuit": "Circuit of the Americas", "country": "USA"},
}

app = FastAPI(title="PITWALL API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@functools.lru_cache(maxsize=1)
def _ready_clean_counts() -> dict[tuple[str, int], int]:
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet", columns=["race", "driver_number", "is_clean_dry_lap"])
    df = df[df["is_clean_dry_lap"]]
    df["driver_number"] = df["driver_number"].astype("int64")
    return df.groupby(["race", "driver_number"]).size().to_dict()


@functools.lru_cache(maxsize=16)
def _load_replay_dict(race_id: str) -> dict:
    gz_path = REPLAY_DIR / f"{race_id}.json.gz"
    if not gz_path.exists():
        raise FileNotFoundError(f"Replay bundle not built for {race_id}")
    with gzip.open(gz_path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _validate_race(race_id: str) -> None:
    if race_id not in IN_SCOPE_RACES:
        raise HTTPException(status_code=404, detail=f"Race '{race_id}' is not in scope")


def _race_summary_from_data(race_id: str) -> tuple[int, int, int]:
    """Return (total_laps, sc_count, vsc_count) from replay bundle or RaceData."""
    gz_path = REPLAY_DIR / f"{race_id}.json.gz"
    if gz_path.exists():
        rep = _load_replay_dict(race_id)
        sc_count = sum(1 for e in rep["events"] if e["type"] == "SC")
        vsc_count = sum(1 for e in rep["events"] if e["type"] == "VSC")
        return int(rep["total_laps"]), sc_count, vsc_count

    data = RaceData.load(race_id)
    total_laps = int(data.laps["lap_number"].dropna().max())
    sc_count = 0
    vsc_count = 0
    prev = "GREEN"
    for row in data.rc.itertuples():
        cur = track_status(data.rc, row.t)
        if cur != prev:
            if cur == "SC":
                sc_count += 1
            elif cur == "VSC":
                vsc_count += 1
            prev = cur
    return total_laps, sc_count, vsc_count


@app.get("/api/races")
def list_races():
    cfg_by_label = {r["label"]: r for r in load_race_config()}
    races = []
    for race_id in IN_SCOPE_RACES:
        cfg = cfg_by_label.get(race_id, {})
        disp = RACE_DISPLAY.get(race_id, {"circuit": race_id, "country": ""})
        has_replay = (REPLAY_DIR / f"{race_id}.json.gz").exists()
        gate_path = REPLAY_DIR / f"{race_id}_gate.json"
        if gate_path.exists():
            replay_ready = bool(has_replay and json.loads(gate_path.read_text(encoding="utf-8")).get("passed", False))
        else:
            replay_ready = has_replay
        total_laps, sc_count, vsc_count = _race_summary_from_data(race_id)
        races.append(
            {
                "id": race_id,
                "session_key": cfg.get("session_key"),
                "year": cfg.get("year"),
                "circuit": disp["circuit"],
                "country": disp["country"],
                "total_laps": total_laps,
                "sc_count": sc_count,
                "vsc_count": vsc_count,
                "has_replay": has_replay,
                "replay_ready": replay_ready,
            }
        )
    return {"races": races}


@app.get("/api/races/{race_id}/meta")
def get_race_meta(race_id: str):
    _validate_race(race_id)
    try:
        rep = _load_replay_dict(race_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    result_by_drv = {r["driver_number"]: r for r in rep["result"]}
    total_laps = int(rep["total_laps"])
    min_classified_laps = math.floor(0.9 * total_laps)
    clean_counts = _ready_clean_counts()

    # Starting positions: order at end of lap 1, fallback to result order
    lap1_rows = []
    for drv_str, drv_laps in rep["laps"].items():
        l1 = next((l for l in drv_laps if l["lap"] == 1 and l["end_ms"] is not None), None)
        if l1 is not None:
            lap1_rows.append((l1["end_ms"], int(drv_str)))
    lap1_rows.sort()
    start_pos_by_drv = {drv: idx for idx, (_, drv) in enumerate(lap1_rows, start=1)}

    drivers_meta = []
    for d in rep["drivers"]:
        drv = int(d["driver_number"])
        res = result_by_drv.get(drv)
        drv_laps = rep["laps"].get(str(drv), [])
        laps_completed = res["laps_completed"] if res else 0
        classified = bool(res and laps_completed >= min_classified_laps)
        finished = classified
        retired_lap = None
        if not finished:
            raw_last_lap = max((l["lap"] for l in drv_laps), default=laps_completed)
            retired_lap = min(total_laps, raw_last_lap)

        last_valid_sample_ms = d.get("last_valid_sample_ms")
        if last_valid_sample_ms is None:
            last_valid_sample_ms = d["samples"][-1][0] if d["samples"] else 0

        clean_laps = clean_counts.get((race_id, drv), 0)
        strategy_available = bool(
            finished
            and clean_laps >= MIN_LAPS_PER_DRIVER
            and laps_completed >= 20
        )

        drivers_meta.append(
            {
                "driver_number": drv,
                "name_acronym": d["name_acronym"],
                "full_name": d["full_name"],
                "team_name": d["team_name"],
                "team_colour": d["team_colour"],
                "start_position": start_pos_by_drv.get(drv),
                "finish_position": res["position"] if res else None,
                "laps_completed": laps_completed,
                "finished": finished,
                "retired_lap": retired_lap,
                "last_valid_sample_ms": last_valid_sample_ms,
                "clean_laps": clean_laps,
                "strategy_available": strategy_available,
            }
        )

    drivers_meta.sort(key=lambda x: (x["finish_position"] or 99, x["driver_number"]))

    return {
        "race": rep["race"],
        "session_key": rep["session_key"],
        "t0_iso": rep["t0_iso"],
        "duration_ms": rep["duration_ms"],
        "sample_hz": rep["sample_hz"],
        "total_laps": rep["total_laps"],
        "events": rep["events"],
        "result": rep["result"],
        "drivers": drivers_meta,
    }


@app.get("/api/races/{race_id}/track")
def get_race_track(race_id: str):
    _validate_race(race_id)
    try:
        rep = _load_replay_dict(race_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    return {
        "race": rep["race"],
        "total_laps": rep["total_laps"],
        "duration_ms": rep["duration_ms"],
        "track": rep["track"],
        "events": rep["events"],
    }


@app.get("/api/races/{race_id}/replay")
def get_race_replay(race_id: str, request: Request):
    _validate_race(race_id)
    gz_path = REPLAY_DIR / f"{race_id}.json.gz"
    if not gz_path.exists():
        raise HTTPException(status_code=404, detail=f"Replay bundle not built for {race_id}")

    accept_encoding = request.headers.get("accept-encoding", "")
    gz_bytes = gz_path.read_bytes()
    if "gzip" in accept_encoding.lower():
        return Response(
            content=gz_bytes,
            media_type="application/json",
            headers={
                "Content-Encoding": "gzip",
                "Vary": "Accept-Encoding",
            },
        )
    return Response(content=gzip.decompress(gz_bytes), media_type="application/json")


class RecommendRequest(BaseModel):
    race: str
    driver: str | int
    lap: int


class SimulateRequest(BaseModel):
    race: str
    driver: str | int
    lap: int
    option: str | None = None
    plan: dict[str, str] | None = None


def _resolve_driver(race_id: str, driver_ref: str | int) -> tuple[int, str, dict]:
    rep = _load_replay_dict(race_id)
    for d in rep["drivers"]:
        if isinstance(driver_ref, int) or str(driver_ref).isdigit():
            if int(d["driver_number"]) == int(driver_ref):
                return int(d["driver_number"]), d["name_acronym"], rep
        if d["name_acronym"].upper() == str(driver_ref).upper():
            return int(d["driver_number"]), d["name_acronym"], rep
    raise HTTPException(status_code=404, detail=f"Driver '{driver_ref}' not found in {race_id}")


@app.post("/api/strategy/recommend")
def post_strategy_recommend(req: RecommendRequest):
    _validate_race(req.race)
    try:
        drv, code, rep = _resolve_driver(req.race, req.driver)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    if req.lap < 15 or req.lap > rep["total_laps"] - 5:
        raise HTTPException(
            status_code=400,
            detail=f"Strategy not available for this driver at this lap (valid range: 15 to {rep['total_laps'] - 5}).",
        )
    job_id = start_recommend_job(req.race, code, drv, req.lap)
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


@app.post("/api/strategy/simulate")
def post_strategy_simulate(req: SimulateRequest):
    _validate_race(req.race)
    try:
        drv, code, rep = _resolve_driver(req.race, req.driver)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    if req.lap < 15 or req.lap > rep["total_laps"] - 5:
        raise HTTPException(
            status_code=400,
            detail=f"Strategy not available for this driver at this lap (valid range: 15 to {rep['total_laps'] - 5}).",
        )

    try:
        return run_strategy_simulation(
            race=req.race,
            code=code,
            drv=drv,
            decision_lap=req.lap,
            option=req.option,
            plan_input=req.plan,
            real_result=rep["result"],
        )
    except (SystemExit, ValueError, KeyError) as e:
        msg = str(e)
        detail = msg if "This driver pits on this lap." in msg else f"Strategy not available for this driver at this lap ({msg})"
        raise HTTPException(status_code=400, detail=detail) from e


if UI_DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(UI_DIST_DIR), html=True), name="ui")
