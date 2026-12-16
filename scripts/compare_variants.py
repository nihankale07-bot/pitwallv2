"""Replay error: current model vs 'learn only driver pace, borrow the rest'.

  python scripts\\compare_variants.py
"""
import json

import pandas as pd

from ghost import (DRY, PROCESSED_DIR, PaceModel, RaceData,   # sets up src path
                   simulate)
from pitwall.pace_model import PRIORS_PATH, priors_from_races

RACES = ["2024_bahrain", "2024_spain", "2023_monza", "2023_abudhabi"]
START = 35

ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"]
prior_races = json.loads(PRIORS_PATH.read_text())["races"]
clean = ready_all[ready_all["is_clean_dry_lap"]]
print("Races behind the frozen priors:", prior_races)
rows = []

for race in RACES:
    data = RaceData.load(race)
    ready = ready_all[ready_all["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= START)]
    train = train.dropna(subset=["lap_duration", "tyre_age", "compound"])
    # borrowed values recomputed WITHOUT the race being tested
    slope, wear = priors_from_races(clean, [x for x in prior_races if x != race])
    models = {"current": PaceModel(slope, wear).fit(train),
              # a huge penalty keeps slope, wear and offsets at borrowed values
              "borrow": PaceModel(slope, wear, lam=1e9).fit(train)}

    for drv, mine in data.laps.groupby("driver_number"):
        mine = mine.sort_values("lap_number")
        done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
        if drv not in models["current"].drivers or START not in done.index:
            continue
        after = mine.shift(-1)
        stop = after["stint_number"].notna() & (after["stint_number"] != mine["stint_number"])
        plan = {int(lap): (new.compound, new.tyre_age) for lap, new in
                zip(mine.loc[stop, "lap_number"], after[stop].itertuples())
                if lap >= START}
        if START in plan or not {c for c, _ in plan.values()} <= DRY:
            continue
        for name, model in models.items():
            try:
                last, sim = simulate(data, ready, model, drv, START, plan, green[race])
            except (SystemExit, KeyError) as e:
                print(f"skipped {race} car {drv}: {e}")
                break
            err = (sim - done.loc[last, "lap_end_time"]).total_seconds()
            rows.append((race, name, drv, err / (last - START)))

r = pd.DataFrame(rows, columns=["race", "model", "driver", "err"])
r["abs"] = r["err"].abs()
print("\nTypical size of error, s per lap (median over drivers)")
print(r.pivot_table(index="race", columns="model", values="abs", aggfunc="median").round(3))
print("\nDirection of error (negative = too fast)")
print(r.pivot_table(index="race", columns="model", values="err", aggfunc="median").round(3))
print("\nDrivers tested:", r.groupby("race")["driver"].nunique().to_dict())