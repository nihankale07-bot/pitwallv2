"""Try every one-stop option for the rest of the race, plus staying out.

  python scripts\\pit_window.py 2024_bahrain VER 35
"""
import json
import sys

import pandas as pd

from ghost import PROCESSED_DIR, PaceModel, RaceData  # sets up src path
from pitwall.ghost import load_green_pit_loss, pit_window_options
from pitwall.pace_model import PRIORS_PATH, offsets_from_races, priors_from_races

race, code, start = sys.argv[1], sys.argv[2].upper(), int(sys.argv[3])
use_variant = "--variant" in sys.argv[4:]
data = RaceData.load(race)
ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
ready = ready[ready["race"] == race].copy()
ready["driver_number"] = ready["driver_number"].astype("int64")
mine = data.laps[data.laps["name_acronym"] == code]
drv = int(mine["driver_number"].iloc[0])

train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)]
if use_variant:
    all_ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    clean = all_ready[all_ready["is_clean_dry_lap"]]
    prior_races = [r for r in json.loads(PRIORS_PATH.read_text())["races"] if r != race]
    slope, wear = priors_from_races(clean, prior_races)
    offset = offsets_from_races(clean, prior_races)
    model = PaceModel(slope, wear, offset=offset).fit(
        train.dropna(subset=["lap_duration", "tyre_age", "compound"]))
else:
    model = PaceModel.from_file().fit(
        train.dropna(subset=["lap_duration", "tyre_age", "compound"]))
if drv not in model.drivers:
    raise SystemExit(f"Too few clean laps for {code} by lap {start}; start later")
green = load_green_pit_loss(race)

results = pit_window_options(data, ready, model, drv, start, green)
print(f"{race} {code} from lap {start}: seconds behind the best option")
for finish, name, _, _ in results[:8]:
    print(f"  {name:24s} +{(finish - results[0][0]).total_seconds():.1f}")
for finish, name, _, _ in results:
    if name == "stay out":
        print(f"  {'(stay out)':24s} +{(finish - results[0][0]).total_seconds():.1f}")