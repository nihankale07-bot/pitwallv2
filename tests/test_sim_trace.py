"""Equality tests: sim_trace.simulate_trace() must match ghost.simulate() exactly."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pitwall.clean import PROCESSED_DIR  # noqa: E402
from pitwall.ghost import actual_stops, simulate  # noqa: E402
from pitwall.pace_model import PaceModel  # noqa: E402
from pitwall.replay import RaceData  # noqa: E402
from webapp.api.sim_trace import plan_from_option, simulate_trace  # noqa: E402


def _setup(race: str, code: str, start: int):
    ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready_all["driver_number"] = ready_all["driver_number"].astype("int64")
    ready = ready_all[ready_all["race"] == race]
    green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"][race]
    data = RaceData.load(race)
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)].dropna(
        subset=["lap_duration", "tyre_age", "compound"]
    )
    model = PaceModel.from_file().fit(train)
    mine = data.laps[data.laps["name_acronym"] == code].sort_values("lap_number")
    drv = int(mine["driver_number"].iloc[0])
    return data, ready, model, drv, mine, green


CASES = [
    ("stay_out_monza_sai", "2023_monza", "SAI", 25, "stay_out"),
    ("real_stops_austin_ver", "2025_austin", "VER", 25, "real"),
    ("alt_pit_lap_austin_ver", "2025_austin", "VER", 25, {28: ("HARD", 0)}),
    ("flexible_sc_singapore_ver", "2023_singapore", "VER", 15, "lap 24 HARD, sooner if SC/VSC"),
    ("second_driver_austin_nor", "2025_austin", "NOR", 25, {32: ("HARD", 0)}),
    ("second_race_bahrain_ver", "2024_bahrain", "VER", 35, {36: ("MEDIUM", 0)}),
]


@pytest.mark.parametrize("case_name,race,code,start,spec", CASES)
def test_sim_trace_matches_simulate_exactly(case_name, race, code, start, spec):
    data, ready, model, drv, mine, green = _setup(race, code, start)
    if spec == "stay_out":
        plan = {}
    elif spec == "real":
        plan = actual_stops(mine, start)
    elif isinstance(spec, str):
        plan, resolved_lap, _, _ = plan_from_option(data, start, spec)
        if case_name == "flexible_sc_singapore_ver":
            # Singapore SC starts around lap 20 (< 24), so flexible must trigger earlier
            assert resolved_lap < 24
    else:
        plan = spec

    exp_last, exp_finish = simulate(data, ready, model, drv, start, plan, green)
    trace = simulate_trace(data, ready, model, drv, start, plan, green)

    assert trace["last_lap"] == exp_last
    assert trace["finish_timestamp"] == exp_finish
    assert len(trace["laps"]) == exp_last - start
    assert trace["pit_laps"] == sorted(k for k in plan if start < k <= exp_last)


def test_real_strategy_zero_delta_all_austin_drivers():
    """Invariant 2a: every strategy_available driver in 2025_austin at lap 25
    gets time_delta_s == 0 and projected_position == real_position with real stops."""
    from fastapi.testclient import TestClient
    from webapp.api.main import app
    from webapp.api.strategy import run_strategy_simulation

    client = TestClient(app)
    meta = client.get("/api/races/2025_austin/meta").json()
    eligible = [d for d in meta["drivers"] if d["strategy_available"]]
    assert len(eligible) == 19  # all except SAI

    checked = 0
    for d in eligible:
        sim = run_strategy_simulation(
            race="2025_austin",
            code=d["name_acronym"],
            drv=d["driver_number"],
            decision_lap=25,
            option="__REAL__",
            real_result=meta["result"],
        )
        assert sim["time_delta_s"] == 0.0
        assert sim["projected_finish_ms"] == sim["real_finish_ms"]
        assert sim["projected_position"] == sim["real_position"]
        assert sim["place_delta"] == 0
        checked += 1
    assert checked == 19


def test_earlier_stop_plausible_delta_ver_nor_ham():
    """Invariant 2b: stopping 5 laps earlier than real stop produces plausible delta."""
    from fastapi.testclient import TestClient
    from webapp.api.main import app
    from webapp.api.strategy import run_strategy_simulation

    client = TestClient(app)
    meta = client.get("/api/races/2025_austin/meta").json()
    data = RaceData.load("2025_austin")

    for code in ("VER", "NOR", "HAM"):
        mine = data.laps[data.laps["name_acronym"] == code].sort_values("lap_number")
        drv = int(mine["driver_number"].iloc[0])
        real_stops = actual_stops(mine, 25)
        assert real_stops, f"Expected stop after lap 25 for {code}"
        real_pit = min(real_stops)
        comp, _ = real_stops[real_pit]
        early_pit = max(26, real_pit - 5)

        sim = run_strategy_simulation(
            race="2025_austin",
            code=code,
            drv=drv,
            decision_lap=25,
            plan_input={str(early_pit): comp},
            real_result=meta["result"],
        )
        print(
            f"[2b] {code}: real_pit={real_pit} {comp}, early_pit={early_pit} {comp} -> "
            f"time_delta_s={sim['time_delta_s']:+.2f}s, "
            f"proj_pos=P{sim['projected_position']} vs real_pos=P{sim['real_position']}"
        )
        assert -25.0 < sim["time_delta_s"] < 25.0
