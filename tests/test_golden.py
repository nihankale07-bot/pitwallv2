"""Golden regression tests for frozen v1 model outputs.

These 3 cases must never change across UI phases.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import monte_carlo  # noqa: E402
from pitwall.clean import PROCESSED_DIR  # noqa: E402
from pitwall.ghost import actual_stops, position, simulate  # noqa: E402
from pitwall.pace_model import PaceModel  # noqa: E402
from pitwall.replay import RaceData  # noqa: E402

GOLDEN_CASES = [
    (
        "2025_austin",
        "VER",
        25,
        0.4365,
        [
            ("lap 27 SOFT, sooner if SC/VSC", [0.0, 0.0, 0.1775, 11.8596]),
            ("lap 28 SOFT, sooner if SC/VSC", [0.0016, 0.0982, 0.0545, 11.4644]),
            ("lap 27 SOFT", [0.0513, 0.0, 0.2951, 12.0082]),
        ],
        56,
        "2025-10-19T20:37:08.487645214+00:00",
        1,
    ),
    (
        "2024_bahrain",
        "VER",
        35,
        0.324,
        [
            ("lap 36 MEDIUM", [0.0, 0.0, 0.036, 3.6807]),
            ("lap 36 MEDIUM, sooner if SC/VSC", [0.0, 0.0, 0.036, 3.6807]),
            ("lap 37 MEDIUM, sooner if SC/VSC", [0.2355, 0.3656, 0.0, 3.0739]),
        ],
        57,
        "2024-03-02T16:35:20.919595741+00:00",
        1,
    ),
    (
        "2023_monza",
        "SAI",
        25,
        0.37,
        [
            ("stay out", [0.0, 0.0, 0.0, 4.3254]),
            ("lap 36 MEDIUM, sooner if SC/VSC", [5.1768, 6.3185, 3.2329, 13.512]),
            ("lap 35 MEDIUM, sooner if SC/VSC", [5.1828, 6.2126, 3.4294, 13.8059]),
        ],
        51,
        "2023-09-03T14:37:13.584853549+00:00",
        3,
    ),
]


@pytest.mark.parametrize(
    "race,code,start,exp_share,exp_top3,exp_last,exp_finish,exp_pos",
    GOLDEN_CASES,
)
def test_golden_v1(race, code, start, exp_share, exp_top3, exp_last, exp_finish, exp_pos):
    table, share = monte_carlo.rank(race, code, start)
    assert share == pytest.approx(exp_share, abs=1e-6)
    got_top3 = [
        (idx, [round(float(x), 4) for x in row])
        for idx, row in table.head(3).iterrows()
    ]
    assert [idx for idx, _ in got_top3] == [idx for idx, _ in exp_top3]
    for (_, got_vals), (_, exp_vals) in zip(got_top3, exp_top3):
        assert got_vals == pytest.approx(exp_vals, abs=1e-4)

    ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready_all["driver_number"] = ready_all["driver_number"].astype("int64")
    green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"]

    data = RaceData.load(race)
    ready = ready_all[ready_all["race"] == race]
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)].dropna(
        subset=["lap_duration", "tyre_age", "compound"]
    )
    model = PaceModel.from_file().fit(train)
    mine = data.laps[data.laps["name_acronym"] == code].sort_values("lap_number")
    drv = int(mine["driver_number"].iloc[0])
    act = actual_stops(mine, start)

    last, sim_t = simulate(data, ready, model, drv, start, act, green[race])
    assert last == exp_last
    assert sim_t == pd.Timestamp(exp_finish)
    assert position(data.laps, drv, last, sim_t) == exp_pos
