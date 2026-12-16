"""What the pace model learned by the fork lap, compared with the whole race.

  python scripts\\show_learned.py 2024_spain 15
"""
import sys

import pandas as pd

from ghost import PROCESSED_DIR, PaceModel   # also sets up the src path

race, start = sys.argv[1], int(sys.argv[2])
ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
clean = ready[(ready["race"] == race) & ready["is_clean_dry_lap"]].dropna(
    subset=["lap_duration", "tyre_age", "compound"])


def learned(train):
    m = PaceModel.from_file().fit(train)
    beta = m.beta[len(m.drivers):] / m.scale      # undo the column scaling
    n = len(m.comps)
    out = {"slope (s/lap)": m.slope + beta[0]}
    offset = {m.comps[0]: 0.0, **dict(zip(m.comps[1:], beta[1 + n:]))}
    for i, c in enumerate(m.comps):
        out[f"wear {c} (s/lap)"] = m.wear[c] + beta[1 + i]
        if c != "SOFT" and "SOFT" in offset:
            out[f"{c} minus SOFT (s)"] = offset[c] - offset["SOFT"]
    return out


prior = PaceModel.from_file()
table = pd.DataFrame({
    "borrowed": {"slope (s/lap)": prior.slope,
                 **{f"wear {c} (s/lap)": w for c, w in prior.wear.items()}},
    "to_fork": learned(clean[clean["lap_number"] <= start]),
    "whole_race": learned(clean),
})
print(table.astype(float).round(3).to_string(na_rep="-"))