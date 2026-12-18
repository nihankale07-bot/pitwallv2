
"""Run the recommendation for every development race and driver.

  python scripts\\backtest.py 35        (35 = decision lap)
"""
import json
import sys

import pandas as pd

from ghost import (DRY, PROCESSED_DIR, PaceModel, RaceData, lap_status, position,
                   simulate)                                   # sets up src path
from monte_carlo import WINDOW, rank
from pitwall.ingest import load_race_config

START = int(sys.argv[1])
VARIANT = sys.argv[2]
PITFILE = "pit_loss.json" if VARIANT == "pooled" else "pit_loss_ownrace.json"
ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
ready_all["driver_number"] = ready_all["driver_number"].astype("int64")
green = json.loads((PROCESSED_DIR / PITFILE).read_text())["per_race"]
races = [r["label"] for r in load_race_config() if r.get("validation")
         and not any(w in r.get("expected", "") for w in ("wet", "red"))]
rows = []

for race in races:
    data = RaceData.load(race)
    ready = ready_all[ready_all["race"] == race]
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= START)]
    model = PaceModel.from_file().fit(
        train.dropna(subset=["lap_duration", "tyre_age", "compound"]))

    for code, mine in data.laps.groupby("name_acronym"):
        mine = mine.sort_values("lap_number")
        done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
        drv = int(mine["driver_number"].iloc[0])
        if drv not in model.drivers or START not in done.index or done.index.max() < START + 5:
            continue
        after = mine.shift(-1)
        changed = after["stint_number"].notna() & (after["stint_number"] != mine["stint_number"])
        actual = {int(lap): (new.compound, new.tyre_age) for lap, new in
                  zip(mine.loc[changed, "lap_number"], after[changed].itertuples())
                  if lap >= START}
        if START in actual or not {c for c, _ in actual.values()} <= DRY:
            continue
        try:
            table, _ = rank(race, code, START)
            fixed = table[~table.index.str.contains("sooner")]
            best, plan, pit_lap = fixed.index[0], {}, None
            if best != "stay out":
                _, lap, comp = best.split()
                pit_lap = int(lap)
                sooner = f"{best}, sooner if SC/VSC"
                if fixed.loc[best, "with_SC"] - table.loc[sooner, "with_SC"] > 0.3:
                    # Plan B: react to a real SC/VSC, using only the status of that lap
                    pit_lap = next((n for n in range(max(START + 1, pit_lap - WINDOW), pit_lap)
                                    if lap_status(data, n) in ("SC", "VSC")), pit_lap)
                plan = {pit_lap: (comp, 0)}
            last, replay = simulate(data, ready, model, drv, START, actual, green[race])
            _, ours = simulate(data, ready, model, drv, START, plan, green[race])
        except (SystemExit, KeyError, ValueError) as e:
            print(f"skipped {race} {code}: {e}")
            continue
        team_lap = min(actual) if actual else None
        rows.append({
            "race": race, "driver": code, "team_pit": team_lap, "our_pit": pit_lap,
            "same_call": (team_lap is None) == (pit_lap is None),
            "lap_gap": None if team_lap is None or pit_lap is None else pit_lap - team_lap,
            "real_pos": position(data.laps, drv, last, done.loc[last, "lap_end_time"]),
            "replay_pos": position(data.laps, drv, last, replay),
            "plan_pos": position(data.laps, drv, last, ours),
            "gain_s": (replay - ours).total_seconds(),
        })

r = pd.DataFrame(rows)
r.to_csv(PROCESSED_DIR / f"backtest_val_{VARIANT}_lap{START}.csv", index=False)
r[["team_pit", "our_pit", "lap_gap"]] = r[["team_pit", "our_pit", "lap_gap"]].astype(float)
r["team_pitted"] = r["team_pit"].notna()
r["we_pit"] = r["our_pit"].notna()
r["places"] = r["replay_pos"] - r["plan_pos"]
r["replay_miss"] = (r["replay_pos"] - r["real_pos"]).abs()
print(f"\nDecision lap {START}: {len(r)} cases")
print(r.groupby("race").agg(cases=("driver", "size"), same_call=("same_call", "mean"),
                            team_pitted=("team_pitted", "mean"), we_pit=("we_pit", "mean"),
                            lap_gap=("lap_gap", lambda s: s.abs().median()),
                            places=("places", "median"), gain_s=("gain_s", "median"),
                            replay_miss=("replay_miss", "median")).round(2).to_string())
print(f"\nOverall: same pit/stay call {r['same_call'].mean():.0%}, "
      f"median pit-lap gap {r['lap_gap'].abs().median()}")