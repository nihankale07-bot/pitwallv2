"""Rank one-stop plans over many simulated futures (safety cars, stop noise, wear error).

  python scripts\\monte_carlo.py 2024_bahrain VER 35
"""
import json
import sys

import numpy as np
import pandas as pd

from ghost import DRY, PROCESSED_DIR, PaceModel, RaceData, lap_time   # sets up src path
from pit_cost import K, pit_loss

SIMS, SEED = 2000, 1
RATE = {"SC": 0.0098, "VSC": 0.0076}   # chance per green lap (your dry-race study)
SECONDS = {"SC": 378, "VSC": 120}      # typical durations
PIT_SD = 0.93                          # stop-to-stop noise
WEAR_SD = 0.015                        # ASSUMPTION: error in wear rate, s per lap of age
WINDOW = 8                             # "flexible": take an SC/VSC up to 8 laps early


def futures(n_laps, lap_secs, rng):
    """(SIMS, n_laps) array: 0 green, 1 SC, 2 VSC."""
    out = np.zeros((SIMS, n_laps), dtype=int)
    for s in range(SIMS):
        lap = 0
        while lap < n_laps:
            u = rng.random()
            name = "SC" if u < RATE["SC"] else "VSC" if u < RATE["SC"] + RATE["VSC"] else None
            if name is None:
                lap += 1
                continue
            length = max(1, round(SECONDS[name] / (lap_secs * K[name])))
            out[s, lap:lap + length] = 1 if name == "SC" else 2
            lap += length + 1          # at least one green lap in between
    return out


def rank(race, code, start):
    data = RaceData.load(race)
    ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready = ready[ready["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    mine = data.laps[data.laps["name_acronym"] == code].set_index("lap_number")
    drv = int(mine["driver_number"].iloc[0])
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)]
    model = PaceModel.from_file().fit(
        train.dropna(subset=["lap_duration", "tyre_age", "compound"]))
    if drv not in model.drivers:
        raise SystemExit(f"Too few clean laps for {code} by lap {start}")
    green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"][race]

    last = int(mine["lap_end_time"].dropna().index.max())
    laps = np.arange(start + 1, last + 1)
    now, age = mine.loc[start, "compound"], mine.loc[start, "tyre_age"]
    used = set(mine.loc[mine.index <= start, "compound"])

    # per compound: lap time on a new tyre, and seconds added per lap of age
    base = {c: np.array([lap_time(model, drv, n, 0, c) for n in laps]) for c in DRY | {now}}
    wear = {c: lap_time(model, drv, start, 1, c) - lap_time(model, drv, start, 0, c)
            for c in DRY | {now}}

    rng = np.random.default_rng(SEED)          # every option faces the SAME futures
    status = futures(len(laps), float(np.median(base[now])), rng)
    factor = np.array([1.0, K["SC"], K["VSC"]])[status]
    error = {c: rng.normal(0, WEAR_SD, SIMS)[:, None] for c in sorted(base)}
    noise = rng.normal(0, PIT_SD, SIMS)
    cost = np.array([pit_loss(race, s, green) for s in ("GREEN", "SC", "VSC")])
    rows = np.arange(SIMS)

    def total(planned, new, flexible):
        old = base[now] + (wear[now] + error[now]) * (age + laps - start)
        if planned is None:
            return (old * factor).sum(axis=1)
        stop = np.full(SIMS, planned)
        if flexible:
            early = (status > 0) & (laps >= planned - WINDOW) & (laps < planned)
            stop = np.where(early.any(axis=1), laps[early.argmax(axis=1)], planned)
        after = laps[None, :] > stop[:, None]
        fresh = base[new] + (wear[new] + error[new]) * (laps - stop[:, None] - 1)
        pit = cost[status[rows, stop - start - 1]] + noise
        return (np.where(after, fresh, old) * factor).sum(axis=1) + pit

    options = {}
    if len(used & DRY) >= 2:
        options["stay out"] = total(None, None, False)
    for c in sorted(DRY):
        if len((used | {c}) & DRY) < 2:
            continue
        for n in range(start + 1, last - 1):
            options[f"lap {n} {c}"] = total(n, c, False)
            options[f"lap {n} {c}, sooner if SC/VSC"] = total(n, c, True)

    t = pd.DataFrame(options)
    quiet = (status == 0).all(axis=1)
    regret = t.sub(t.min(axis=1), axis=0)      # loss vs the best choice in that future
    mean = t.mean()
    out = pd.DataFrame({
        "average": mean - mean.min(),
        "no_SC": t[quiet].mean() - t[quiet].mean().min(),
        "with_SC": t[~quiet].mean() - t[~quiet].mean().min(),
        "bad_case": regret.quantile(0.9),
    }).sort_values("average")
    return out, float((~quiet).mean())


if __name__ == "__main__":
    table, share = rank(sys.argv[1], sys.argv[2].upper(), int(sys.argv[3]))
    print(f"{share:.0%} of futures had at least one SC or VSC")
    print("Seconds behind the best option (lower is better)")
    print(table.head(10).round(1).to_string())
    if "stay out" in table.index:
        print("\nstay out:", table.loc["stay out"].round(1).to_dict())