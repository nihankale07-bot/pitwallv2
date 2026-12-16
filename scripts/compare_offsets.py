"""Replay error: current model vs borrowed compound offsets variant at fork laps 15, 25, 35.

  python scripts\\compare_offsets.py
"""
import json

import pandas as pd

from ghost import (DRY, PROCESSED_DIR, PaceModel, RaceData,   # sets up src path
                   simulate)
from pitwall.pace_model import PRIORS_PATH, offsets_from_races, priors_from_races

RACES = ["2024_bahrain", "2024_spain", "2023_monza", "2023_abudhabi"]
FORK_LAPS = [15, 25, 35]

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
    others = [x for x in prior_races if x != race]
    slope, wear = priors_from_races(clean, others)
    offset = offsets_from_races(clean, others)
    print(f"  {race} LOO offsets: { {k: round(v, 3) for k, v in offset.items()} }")

    for start in FORK_LAPS:
        train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)]
        train = train.dropna(subset=["lap_duration", "tyre_age", "compound"])
        models = {
            "current": PaceModel(slope, wear).fit(train),
            "variant": PaceModel(slope, wear, offset=offset).fit(train),
        }

        for drv, mine in data.laps.groupby("driver_number"):
            mine = mine.sort_values("lap_number")
            done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
            if drv not in models["current"].drivers or start not in done.index:
                continue
            after = mine.shift(-1)
            stop = after["stint_number"].notna() & (after["stint_number"] != mine["stint_number"])
            plan = {
                int(lap): (new.compound, new.tyre_age)
                for lap, new in zip(mine.loc[stop, "lap_number"], after[stop].itertuples())
                if lap >= start
            }
            if start in plan or not {c for c, _ in plan.values()} <= DRY:
                continue
            for name, model in models.items():
                try:
                    last, sim = simulate(data, ready, model, drv, start, plan, green[race])
                except (SystemExit, KeyError) as e:
                    print(f"skipped {race} lap {start} car {drv}: {e}")
                    break
                err = (sim - done.loc[last, "lap_end_time"]).total_seconds()
                rows.append((start, race, name, drv, err / (last - start)))

r = pd.DataFrame(rows, columns=["fork_lap", "race", "model", "driver", "err"])
r["abs"] = r["err"].abs()

adopt_ok = True
for start in FORK_LAPS:
    sub = r[r["fork_lap"] == start]
    piv = sub.pivot_table(index="race", columns="model", values="abs", aggfunc="median")
    piv["diff"] = piv["variant"] - piv["current"]
    avg_cur = piv["current"].mean()
    avg_var = piv["variant"].mean()
    avg_diff = avg_var - avg_cur
    max_worse = piv["diff"].max()
    ok = (avg_diff <= 0.0) and (max_worse <= 0.1)
    adopt_ok = adopt_ok and ok
    print(f"\n=== Fork lap {start} (median abs error, s/lap) ===")
    print(piv.round(4))
    print(f"Average: current={avg_cur:.4f}  variant={avg_var:.4f}  diff={avg_diff:+.4f}  max_worse={max_worse:+.4f}  -> {'PASS' if ok else 'FAIL'}")

print(f"\nOVERALL VERDICT: {'ADOPT' if adopt_ok else 'REJECT'}")
