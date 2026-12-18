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
