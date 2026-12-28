"""Background strategy recommendation (with disk cache) and trace simulation."""
import json
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
SCRIPTS_DIR = ROOT / "scripts"
for p in (str(SRC_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import monte_carlo  # noqa: E402
from pitwall.clean import PROCESSED_DIR  # noqa: E402
from pitwall.ghost import (actual_stops, fit_at_lap,  # noqa: E402
                           load_green_pit_loss, position)
from pitwall.replay import RaceData  # noqa: E402
from webapp.api.sim_trace import plan_from_option, simulate_trace  # noqa: E402

CACHE_DIR = PROCESSED_DIR / "strategy_cache"
_EXECUTOR = ThreadPoolExecutor(max_workers=2)
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()


def _format_option_label(opt: str) -> tuple[str, bool, int | None, str | None]:
    opt = opt.strip()
    if opt == "stay out":
        return "Stay out", False, None, None
    flexible = opt.endswith(", sooner if SC/VSC")
    base = opt.replace(", sooner if SC/VSC", "").strip()
    _, lap_s, comp = base.split()
    pit_lap = int(lap_s)
    comp = comp.upper()
    if flexible:
        label = (
            f"Pit lap {pit_lap} → {comp} "
            "(pits earlier only if a safety car or VSC actually happens, as in the real race)"
        )
    else:
        label = f"Pit lap {pit_lap} → {comp}"
    return label, flexible, pit_lap, comp


def _row_dict(opt: str, row: pd.Series) -> dict:
    label, flexible, pit_lap, comp = _format_option_label(opt)
    return {
        "id": opt,
        "label": label,
        "flexible": flexible,
        "pit_lap": pit_lap,
        "compound": comp,
        "average": round(float(row["average"]), 2),
        "no_sc": round(float(row["no_SC"]), 2),
        "with_sc": round(float(row["with_SC"]), 2),
        "bad_case": round(float(row["bad_case"]), 2),
    }


def _real_team_call(data: RaceData, drv: int, decision_lap: int) -> dict:
    mine = data.laps[data.laps["driver_number"] == drv].sort_values("lap_number")
    actual = actual_stops(mine, decision_lap)
    if not actual:
        return {"stops": [], "label": "Stay out"}
    stops = [{"lap": int(lap), "compound": str(comp)} for lap, (comp, _) in sorted(actual.items())]
    parts = [f"lap {s['lap']} → {s['compound']}" for s in stops]
    return {"stops": stops, "label": "Pit " + ", ".join(parts)}


def _cache_path(race: str, code: str, lap: int) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{race}__{code}__{lap}.json"


def _run_recommend_job(job_id: str, race: str, code: str, drv: int, lap: int) -> None:
    t_start = time.perf_counter()
    with _JOBS_LOCK:
        _JOBS[job_id]["status"] = "running"
        _JOBS[job_id]["progress"] = 0.25

    try:
        data = RaceData.load(race)
        mine = data.laps[data.laps["driver_number"] == drv]
        last_lap = int(mine["lap_end_time"].dropna().index.max()) if not mine.empty else 0
        # validate lap range
        done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
        if lap < 15 or lap > int(done.index.max()) - 5:
            raise ValueError(f"Decision lap {lap} must be between 15 and {int(done.index.max()) - 5}.")
        real_plan = actual_stops(mine, lap)
        if lap in real_plan:
            raise ValueError("This driver pits on this lap. Pause on a different lap to get a recommendation.")

        table, share = monte_carlo.rank(race, code, lap)
        with _JOBS_LOCK:
            _JOBS[job_id]["progress"] = 0.85

        top5 = [_row_dict(idx, row) for idx, row in table.head(5).iterrows()]
        stay_out = _row_dict("stay out", table.loc["stay out"]) if "stay out" in table.index else None
        real_call = _real_team_call(data, drv, lap)
        elapsed_s = round(time.perf_counter() - t_start, 2)

        result = {
            "race": race,
            "driver": code,
            "driver_number": drv,
            "decision_lap": lap,
            "share_with_sc": round(float(share), 4),
            "elapsed_s": elapsed_s,
            "cached": False,
            "options": top5,
            "stay_out": stay_out,
            "real_team_call": real_call,
        }
        _cache_path(race, code, lap).write_text(json.dumps(result), encoding="utf-8")

        with _JOBS_LOCK:
            _JOBS[job_id]["status"] = "done"
            _JOBS[job_id]["progress"] = 1.0
            _JOBS[job_id]["result"] = result
    except (SystemExit, ValueError, KeyError, Exception) as e:
        msg = str(e)
        with _JOBS_LOCK:
            _JOBS[job_id]["status"] = "error"
            _JOBS[job_id]["progress"] = 1.0
            if "This driver pits on this lap." in msg:
                _JOBS[job_id]["error"] = msg
            else:
                _JOBS[job_id]["error"] = f"Strategy not available for this driver at this lap ({msg})"


def start_recommend_job(race: str, code: str, drv: int, lap: int) -> str:
    job_id = uuid.uuid4().hex[:12]
    data = RaceData.load(race)
    mine = data.laps[data.laps["driver_number"] == drv]
    if lap in actual_stops(mine, lap):
        with _JOBS_LOCK:
            _JOBS[job_id] = {
                "job_id": job_id,
                "status": "error",
                "progress": 1.0,
                "error": "This driver pits on this lap. Pause on a different lap to get a recommendation.",
                "result": None,
            }
        return job_id

    cp = _cache_path(race, code, lap)
    if cp.exists():
        cached_res = json.loads(cp.read_text(encoding="utf-8"))
        cached_res["cached"] = True
        with _JOBS_LOCK:
            _JOBS[job_id] = {
                "job_id": job_id,
                "status": "done",
                "progress": 1.0,
                "error": None,
                "result": cached_res,
            }
        return job_id

    with _JOBS_LOCK:
        _JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0.05,
            "error": None,
            "result": None,
        }
    _EXECUTOR.submit(_run_recommend_job, job_id, race, code, drv, lap)
    return job_id


def get_job(job_id: str) -> dict | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return dict(job) if job else None


def run_strategy_simulation(
    race: str,
    code: str,
    drv: int,
    decision_lap: int,
    option: str | None = None,
    plan_input: dict[str, str] | None = None,
    real_result: list[dict] | None = None,
) -> dict:
    data = RaceData.load(race)
    ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready_all["driver_number"] = ready_all["driver_number"].astype("int64")
    ready = ready_all[ready_all["race"] == race]

    model = fit_at_lap(ready, decision_lap, drv)
    green_loss = load_green_pit_loss(race)

    mine = data.laps[data.laps["driver_number"] == drv].sort_values("lap_number")
    real_plan = actual_stops(mine, decision_lap)
    if decision_lap in real_plan:
        raise ValueError("This driver pits on this lap. Pause on a different lap to get a recommendation.")
    if not {c for c, _ in real_plan.values()} <= {"SOFT", "MEDIUM", "HARD"}:
        raise ValueError("Wet tyres are not supported.")

    used_early_sc = False
    if option == "__REAL__":
        plan = real_plan
        option_label = "Real team strategy"
    elif option is not None:
        plan, resolved_lap, comp, used_early_sc = plan_from_option(data, decision_lap, option)
        option_label = option
    elif plan_input is not None:
        plan = {int(k): (str(v).upper(), 0) for k, v in plan_input.items()}
        option_label = None
    else:
        plan = {}
        option_label = None

    sim_real = simulate_trace(data, ready, model, drv, decision_lap, real_plan, green_loss)
    sim_chosen = simulate_trace(data, ready, model, drv, decision_lap, plan, green_loss)

    delta_td = sim_chosen["finish_timestamp"] - sim_real["finish_timestamp"]
    time_delta_s = delta_td.total_seconds()

    done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
    last_lap = sim_chosen["last_lap"]
    decision_ts = done.loc[decision_lap, "lap_end_time"]
    real_finish_ts = done.loc[last_lap, "lap_end_time"]
    projected_finish_ts = real_finish_ts + delta_td

    t0 = data.laps["date_start"].dropna().min()
    decision_end_ms = int(round((decision_ts.value - t0.value) / 1e6))
    real_finish_ms = int(round((real_finish_ts.value - t0.value) / 1e6))
    projected_finish_ms = int(round((projected_finish_ts.value - t0.value) / 1e6))

    # Scale sim_chosen's lap durations so total matches projected_finish_ms - decision_end_ms
    raw_total_s = sum(l["duration_s"] for l in sim_chosen["laps"])
    proj_total_s = (projected_finish_ts - decision_ts).total_seconds()
    scale = (proj_total_s / raw_total_s) if raw_total_s > 0 else 1.0
    scaled_laps = []
    cur_t = decision_ts
    for l in sim_chosen["laps"]:
        dur_s = l["duration_s"] * scale
        nxt_t = cur_t + pd.Timedelta(seconds=dur_s)
        scaled_laps.append(
            {
                **l,
                "duration_s": float(dur_s),
                "start_ms": int(round((cur_t.value - t0.value) / 1e6)),
                "end_ms": int(round((nxt_t.value - t0.value) / 1e6)),
            }
        )
        cur_t = nxt_t
    if scaled_laps:
        scaled_laps[-1]["end_ms"] = projected_finish_ms

    real_pos = position(data.laps, drv, last_lap, real_finish_ts)
    proj_pos = position(data.laps, drv, last_lap, projected_finish_ts)

    # Projected classification vs real classification
    projected_classification = []
    if real_result:
        rows = []
        for r in real_result:
            if r["driver_number"] == drv:
                rows.append(
                    {
                        "driver_number": drv,
                        "name_acronym": code,
                        "laps_completed": last_lap,
                        "finish_ms": projected_finish_ms,
                        "is_my_driver": True,
                    }
                )
            else:
                rows.append(
                    {
                        "driver_number": r["driver_number"],
                        "name_acronym": r["name_acronym"],
                        "laps_completed": r["laps_completed"],
                        "finish_ms": r["finish_ms"],
                        "is_my_driver": False,
                    }
                )
        rows.sort(key=lambda x: (-x["laps_completed"], x["finish_ms"]))
        winner_ms = rows[0]["finish_ms"]
        winner_laps = rows[0]["laps_completed"]
        for pos_i, r in enumerate(rows, start=1):
            gap_s = round((r["finish_ms"] - winner_ms) / 1000.0, 3) if r["laps_completed"] == winner_laps else None
            projected_classification.append(
                {
                    "position": pos_i,
                    "driver_number": r["driver_number"],
                    "name_acronym": r["name_acronym"],
                    "laps_completed": r["laps_completed"],
                    "finish_ms": r["finish_ms"],
                    "gap_s": gap_s,
                    "is_my_driver": r["is_my_driver"],
                }
            )

    return {
        "race": race,
        "driver": code,
        "driver_number": drv,
        "decision_lap": decision_lap,
        "decision_end_ms": decision_end_ms,
        "option": option_label,
        "used_early_sc": used_early_sc,
        "last_lap": last_lap,
        "pit_laps": sim_chosen["pit_laps"],
        "laps": scaled_laps,
        "sim_real_finish_ms": sim_real["finish_ms"],
        "sim_chosen_finish_ms": sim_chosen["finish_ms"],
        "projected_finish_ms": projected_finish_ms,
        "real_finish_ms": real_finish_ms,
        "time_delta_s": round(time_delta_s, 2),
        "projected_position": proj_pos,
        "real_position": real_pos,
        "place_delta": real_pos - proj_pos,
        "winner": projected_classification[0]["name_acronym"] if projected_classification else None,
        "projected_classification": projected_classification,
        "real_classification": real_result or [],
    }
