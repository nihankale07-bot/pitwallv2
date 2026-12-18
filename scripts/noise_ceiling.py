import numpy as np
import pandas as pd

from pitwall.evaluate import _load, _split
from pitwall.pace import fit_race

# walk-forward v1 MAE per race, from scripts\test_medium_curve.py output
WF = {"2023_abudhabi": 0.3652, "2023_monza": 0.3447, "2023_singapore": 0.8696,
      "2024_bahrain": 0.3411, "2024_monaco": 0.7748, "2024_spain": 0.5860}

df = _load()
dev, _ = _split()
rows = []
for race in dev:
    _, resid = fit_race(df[df["race"] == race], return_resid=True)
    ins = float(resid.abs().mean())
    rows.append({"race": race, "in_sample": round(ins, 3), "walk_fwd": WF[race],
                 "ratio": round(WF[race] / ins, 2)})
t = pd.DataFrame(rows)
print(t.to_string(index=False))
n = int((t["ratio"] >= 1.25).sum())
print(f"\nratio >= 1.25 in {n}/6 races:", "STRUCTURE TO MODEL" if n >= 4 else "NOISE CEILING")