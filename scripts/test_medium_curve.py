import numpy as np
import pandas as pd

from pitwall.evaluate import (CUTOFFS, HORIZON, LAM, _load, _split, _prior_from,
                              _ridge_predict)
from pitwall.pace import fit_race

df = _load()
dev, _ = _split()
data = {r: df[df["race"] == r].copy() for r in dev}
for d in data.values():
    d["sq_MEDIUM"] = np.where(d["compound"] == "MEDIUM",
                              d["tyre_age"].astype(float) ** 2, 0.0)

lin = {r: fit_race(d) for r, d in data.items()}
quad = {r: fit_race(d, extra_cols=["sq_MEDIUM"]) for r, d in data.items()}

rows = []
for race, d in data.items():
    s1, w1 = _prior_from(lin, exclude=race)
    s2, w2 = _prior_from(quad, exclude=race)
    curve = float(np.median([quad[r]["x_sq_MEDIUM"] for r in dev
                             if r != race and (data[r]["compound"] == "MEDIUM").any()]))
    bend = curve * d["sq_MEDIUM"]
    flat = d.assign(lap_duration=d["lap_duration"] - bend)

    for K in CUTOFFS:
        window = (d["lap_number"] > K) & (d["lap_number"] <= K + HORIZON)
        test = d[window]
        if len(test) < 20:
            continue
        p1 = _ridge_predict(d[d["lap_number"] <= K], test, s1, w1, LAM)
        p2 = _ridge_predict(flat[flat["lap_number"] <= K], flat[window], s2, w2, LAM)
        p2 = p2 + bend.loc[p2.index]
        idx = p1.index.intersection(p2.index)
        actual = test.loc[idx, "lap_duration"]
        rows.append({"race": race, "K": K, "n": len(idx),
                     "v1": (p1.loc[idx] - actual).abs().sum(),
                     "v2": (p2.loc[idx] - actual).abs().sum()})

t = pd.DataFrame(rows)
g = t.groupby("race")[["n", "v1", "v2"]].sum()
per = g[["v1", "v2"]].div(g["n"], axis=0)
print(per.round(4))

pooled = t[["v1", "v2"]].sum() / t["n"].sum()
gain = 1 - pooled["v2"] / pooled["v1"]
better = int((per.drop("2024_bahrain")["v2"] < per.drop("2024_bahrain")["v1"]).sum())
print(f"\npooled v1={pooled['v1']:.4f} v2={pooled['v2']:.4f} gain={gain:.1%} better={better}/5")
print("PASS" if gain >= 0.03 and better >= 4 else "FAIL")