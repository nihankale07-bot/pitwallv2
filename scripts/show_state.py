import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.replay import RaceData, state_at_lap, time_of_lap, get_state, track_status

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)

    d = RaceData.load("2024_bahrain")
    drivers, race = state_at_lap(d, 20)
    print("BAHRAIN, leader completes lap 20")
    print({k: v for k, v in race.items()})
    print(drivers[["position", "name_acronym", "current_lap", "laps_done", "last_lap_time",
                   "compound", "tyre_age_at_lap_start", "stops_made"]].to_string())

    mid = time_of_lap(d, 20) + pd.Timedelta(seconds=45)
    drivers, race = get_state(d, mid)
    print("\nSame race, 45 s later (cars part-way through lap 21): laps_done spread =",
          sorted(drivers["laps_done"].unique()))

    for label, laps in [("2023_singapore", list(range(18, 25)) + list(range(42, 47))),
                        ("2024_brazil", list(range(26, 36)))]:
        dd = RaceData.load(label)
        print(f"\nTRACK STATUS when the leader completes each lap, {label}")
        print({lap: track_status(dd.rc, time_of_lap(dd, lap)) for lap in laps})