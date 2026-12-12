import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from pitwall.clean import PROCESSED_DIR
from pitwall.ingest import load_race_config
from pitwall.pace_model import PaceModel, priors_from_races, save_priors

SKIP = {"2024_brazil", "2024_britain"}

if __name__ == "__main__":
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    df = df[df["is_clean_dry_lap"]].dropna(subset=["lap_duration", "tyre_age", "compound"])
    cfg = load_race_config()
    dev = [r["label"] for r in cfg if not r.get("holdout") and r["label"] not in SKIP]
    usable = [r["label"] for r in cfg if r["label"] not in SKIP]

    # 1) CHECK: the class must reproduce the earlier numbers (Abu Dhabi K=15 -> 0.390)
    others = [r for r in dev if r != "2023_abudhabi"]
    slope, wear = priors_from_races(df, others)
    d = df[df["race"] == "2023_abudhabi"]
    train = d[d["lap_number"] <= 15]
    test = d[(d["lap_number"] > 15) & (d["lap_number"] <= 25)]
    model = PaceModel(slope, wear).fit(train)
    pred = model.predict(test["driver_number"], test["lap_number"],
                         test["tyre_age"], test["compound"])
    ok = ~np.isnan(pred)
    mae = np.abs(pred[ok] - test["lap_duration"].to_numpy()[ok]).mean()
    print(f"CHECK Abu Dhabi K=15: MAE = {mae:.3f}  (expected 0.390)  n = {int(ok.sum())} (expected 179)")

    # 2) FREEZE: production priors from all usable dry races
    slope, wear = priors_from_races(df, usable)
    save_priors(slope, wear, usable)
    print("\nSaved production priors from", len(usable), "races:")
    print("  slope:", round(slope, 4))
    print("  wear :", {c: round(w, 4) for c, w in wear.items()})