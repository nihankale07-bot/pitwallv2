"""Ghost-field simulator: one driver is simulated, rivals replay their real laps.

  python scripts\\ghost.py 2024_bahrain VER 15            (actual strategy)
  python scripts\\ghost.py 2024_bahrain VER 15 20:HARD    (what if)

15 = last real lap before the simulation takes over. 20:HARD = pit at the end
of lap 20 for new hards. Dry races only; red flags are not supported.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pitwall.clean import PROCESSED_DIR
from pitwall.ghost import (DRY, actual_stops, fit_at_lap, lap_status, lap_time,
                           load_green_pit_loss, position, simulate)
from pitwall.pace_model import PaceModel
from pitwall.replay import RaceData, time_of_lap, track_status


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    race, code, start = sys.argv[1], sys.argv[2].upper(), int(sys.argv[3])

    data = RaceData.load(race)
    ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready = ready[ready["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    drv = int(data.laps.loc[data.laps["name_acronym"] == code, "driver_number"].iloc[0])

    # Fit only on what had happened by the fork lap
    try:
        model = fit_at_lap(ready, start, drv)
    except ValueError as e:
        raise SystemExit(f"Too few clean laps for {code} by lap {start}; start later") from e

    green_loss = load_green_pit_loss(race)

    mine = data.laps[data.laps["driver_number"] == drv].sort_values("lap_number")
    actual = actual_stops(mine, start)
    if start in actual:
        raise SystemExit(f"{code} pitted on lap {start}; pick another start lap")
    if not {c for c, _ in actual.values()} <= DRY:
        raise SystemExit("Wet tyres are not supported")

    try:
        last, sim = simulate(data, ready, model, drv, start, actual, green_loss)
    except ValueError as e:
        raise SystemExit(str(e)) from e
    real = mine.set_index("lap_number").loc[last, "lap_end_time"]
    error = (sim - real).total_seconds()
    print(f"{race} {code}: simulated laps {start + 1}-{last}")
    print(f"actual stops after lap {start}: "
          f"{ {k: v[0] for k, v in actual.items()} }")
    print(f"REAL    P{position(data.laps, drv, last, real)}")
    print(f"REPLAY  P{position(data.laps, drv, last, sim)}  "
          f"error {error:+.1f}s ({error / (last - start):+.3f}s per lap)")

    if len(sys.argv) > 4:
        plan = {}
        for arg in sys.argv[4:]:
            lap, comp = arg.split(":")
            if not start <= int(lap) < last or comp.upper() not in DRY:
                raise SystemExit(f"Bad stop: {arg}")
            plan[int(lap)] = (comp.upper(), 0)
        try:
            _, alt = simulate(data, ready, model, drv, start, plan, green_loss)
        except ValueError as e:
            raise SystemExit(str(e)) from e
        print(f"WHAT-IF P{position(data.laps, drv, last, alt)}  "
              f"{(alt - sim).total_seconds():+.1f}s vs replay (negative = faster)")


if __name__ == "__main__":
    main()