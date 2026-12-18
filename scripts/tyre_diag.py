import json
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.pace import fit_race
from pitwall.pace_model import COMPOUNDS, PRIORS_PATH

dev = json.loads(PRIORS_PATH.read_text(encoding="utf-8"))["races"]
print("Development races:", dev)

df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
df = df[df["is_clean_dry_lap"]]

rows = []
for race in dev:
    d = df[df["race"] == race].copy()
    lin = fit_race(d)
    used = [c for c in COMPOUNDS if (d["compound"] == c).sum() >= 30]
    for c in used:
        d[f"sq_{c}"] = np.where(d["compound"] == c, d["tyre_age"].astype(float) ** 2, 0.0)
    quad = fit_race(d, extra_cols=[f"sq_{c}" for c in used])
    for c in used:
        rows.append({
            "race": race, "compound": c,
            "laps": int((d["compound"] == c).sum()),
            "max_age": int(d.loc[d["compound"] == c, "tyre_age"].max()),
            "wear_linear": lin.get(f"wear_{c}"),
            "curve": quad[f"x_sq_{c}"],
            "se": quad[f"se_x_sq_{c}"],
            "rmse_gain": lin["rmse"] - quad["rmse"],
        })

t = pd.DataFrame(rows)
print(t.round(4).to_string(index=False))

print()
for c, g in t.groupby("compound"):
    n, pos = len(g), int((g["curve"] > 0).sum())
    real = n >= 4 and max(pos, n - pos) / n >= 0.75
    print(f"{c}: races={n} positive={pos} median_curve={g['curve'].median():.5f} real={real}")