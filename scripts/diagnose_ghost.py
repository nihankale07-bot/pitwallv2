"""Where does the ghost's error come from? Predicted minus real lap time, by stint.

  python scripts\\diagnose_ghost.py 2024_spain VER 15
"""
import sys

import pandas as pd

from ghost import PROCESSED_DIR, PaceModel, lap_time   # also sets up the src path

race, code, start = sys.argv[1], sys.argv[2].upper(), int(sys.argv[3])
ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
ready = ready[ready["race"] == race]
clean = ready[ready["is_clean_dry_lap"]].dropna(
    subset=["lap_duration", "tyre_age", "compound"])
early = clean[clean["lap_number"] <= start]

mine = clean[(clean["name_acronym"] == code) & (clean["lap_number"] > start)].copy()
print("Laps per compound available at the fork:",
      early["compound"].value_counts().to_dict())

for name, train in (("to_fork", early), ("whole_race", clean)):
    model = PaceModel.from_file().fit(train)
    mine[name] = [lap_time(model, int(r.driver_number), r.lap_number,
                           r.tyre_age, r.compound) - r.lap_duration
                  for r in mine.itertuples()]

print("\nPredicted minus real, seconds per lap (negative = model too fast)")
print(mine.groupby(["stint_number", "compound"])
      .agg(laps=("lap_number", "size"), first=("lap_number", "min"),
           to_fork=("to_fork", "mean"), whole_race=("whole_race", "mean"))
      .round(2))