"""Which ridge strength? Priors come from development races only.

  python scripts\\tune_lambda.py
"""
import json

import pandas as pd

from ghost import (DRY, PROCESSED_DIR, PaceModel, RaceData,   # sets up src path
                   simulate)
from pitwall.ingest import load_race_config
from pitwall.pace_model import PRIORS_PATH, priors_from_races

RACES = ["2024_bahrain", "2024_spain", "2023_monza", "2023_abudhabi"]
START = 15
LAMS = [30, 100, 300, 1000, 3000]     # fixed before looking at results
HOLDOUT = {r["label"] for r in load_race_config() if r.get("holdout")}

ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"]
prior_races = json.loads(PRIORS_PATH.read_text())["races"]
clean = ready_all[ready_all["is_clean_dry_lap"]]
prior_races = [x for x in prior_races if x not in HOLDOUT]
print("Borrowing from:", prior_races)
rows = []

for race in RACES:
    data = RaceData.load(race)
    ready = ready_all[ready_all["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= START)]
    train = train.dropna(subset=["lap_duration", "tyre_age", "compound"])
    # borrowed values recomputed WITHOUT the race being tested
    slope, wear = priors_from_races(clean, [x for x in prior_races if x != race])
    models = {lam: PaceModel(slope, wear, lam=lam).fit(train) for lam in LAMS}

    for drv, mine in data.laps.groupby("driver_number"):
        mine = mine.sort_values("lap_number")
        done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
        if drv not in models[30].drivers or START not in done.index:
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

r = pd.DataFrame(rows, columns=["race", "lam", "driver", "err"])
r["abs"] = r["err"].abs()
t = r.pivot_table(index="race", columns="lam", values="abs", aggfunc="median")
print("\nMedian error, s per lap, by ridge strength")
print(t.round(3))

print("\nStrength chosen on the other races, scored on the one left out")
scores = []
for race in t.index:
    lam = t.drop(race).mean().idxmin()
    scores.append(t.loc[race, lam])
    print(f"  {race:16s} lambda={lam:<5} error={t.loc[race, lam]:.3f}  now={t.loc[race, 30]:.3f}")

safe = [lam for lam in t.columns if (t[lam] - t[30] <= 0.1).all()]
best = t[safe].mean().idxmin()
passed = sum(scores) / len(scores) < t[30].mean() and best != 30
print(f"\nVERDICT: {'adopt lambda=' + str(best) if passed else 'keep lambda=30'}")