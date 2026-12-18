import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.evaluate import (CUTOFFS, HORIZON, LAM, _load, _split, _prior_from,
                              _ridge_predict)
from pitwall.pace import fit_race
from pitwall.traffic import add_gap_ahead

raw = add_gap_ahead(pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet"))
flag = raw[["is_neutralised", "is_restart_lap", "is_red_flag"]].fillna(False).astype(bool).any(axis=1)

df = _load()
dev, _ = _split()
fits = {r: fit_race(df[df["race"] == r]) for r in dev}

rows = []
for race in dev:
    d = df[df["race"] == race]
    slope, wear = _prior_from(fits, exclude=race)
    neutral = np.sort(raw.loc[flag & (raw["race"] == race), "lap_number"].unique())
    for K in CUTOFFS:
        test = d[(d["lap_number"] > K) & (d["lap_number"] <= K + HORIZON)]
        if len(test) < 20:
            continue
        pred = _ridge_predict(d[d["lap_number"] <= K], test, slope, wear, LAM).dropna()
        t = test.loc[pred.index]
        laps_t = t["lap_number"].to_numpy()
        if len(neutral) == 0:
            since = np.full(len(laps_t), np.nan)
        else:
            i = np.searchsorted(neutral, laps_t, side="right") - 1
            since = np.where(i >= 0, laps_t - neutral[np.clip(i, 0, None)], np.nan)
        gap = raw.loc[t.index, "gap_ahead_start"].to_numpy()
        cat = np.where(since <= 5, "post_neutral", np.where(gap < 2, "traffic", "free"))
        rows.append(pd.DataFrame({"race": race, "cat": cat,
                                  "err": (pred - t["lap_duration"]).abs().to_numpy()}))

res = pd.concat(rows, ignore_index=True)
s = res.groupby("cat")["err"].agg(laps="size", mae="mean", total="sum")
s["share_laps"] = s["laps"] / s["laps"].sum()
s["share_err"] = s["total"] / s["total"].sum()
print(s.round(3))
print("\nMAE by race and category")
print(res.pivot_table(index="race", columns="cat", values="err", aggfunc="mean").round(3))
print("\nLaps by race and category")
print(res.pivot_table(index="race", columns="cat", values="err", aggfunc="size").fillna(0).astype(int))

pn = s.loc["post_neutral"] if "post_neutral" in s.index else None
if pn is not None and pn["share_err"] >= 0.30 and pn["share_laps"] <= 0.20:
    print("\nRULE 1: neutralisation handling")
elif "traffic" in s.index and "free" in s.index and s.loc["traffic", "mae"] - s.loc["free", "mae"] >= 0.15:
    print("\nRULE 2: traffic")
else:
    print("\nRULE 3: free air")