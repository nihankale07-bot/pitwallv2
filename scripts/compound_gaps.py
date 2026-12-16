"""Pace gap between dry compounds in each development race (whole-race free fit)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.ingest import load_race_config
from pitwall.pace import fit_race

df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
df = df[df["is_clean_dry_lap"]]
skip = {"2024_brazil", "2024_britain"}

rows = []
for r in load_race_config():
    if r.get("holdout") or r["label"] in skip:
        continue
    fit = fit_race(df[df["race"] == r["label"]])
    off = {fit["ref"]: 0.0}
    off.update({k.split("_")[1]: v for k, v in fit.items() if k.startswith("offset_")})
    row = {"race": r["label"], "rank_ok": fit["rank_ok"]}
    for a, b in (("MEDIUM", "SOFT"), ("HARD", "MEDIUM"), ("HARD", "SOFT")):
        if a in off and b in off:
            row[f"{a}-{b}"] = round(off[a] - off[b], 3)
    rows.append(row)

print("Seconds per lap on new tyres (positive = first compound is slower)")
print(pd.DataFrame(rows).to_string(index=False, na_rep="-"))