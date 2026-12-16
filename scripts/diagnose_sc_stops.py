import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from pitwall.clean import PROCESSED_DIR
from pitwall.neutral_params import SKIP_RACES, MIN_FIELD

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    df = pd.read_parquet(PROCESSED_DIR / "laps_tagged_all.parquet")
    df = df[~df["race"].isin(SKIP_RACES)].sort_values(
        ["race", "driver_number", "lap_number"]).reset_index(drop=True)
    df["is_neutral"] = df["is_sc"] | df["is_vsc"]

    free = df[~df["is_pit_in_lap"] & ~df["is_pit_out_lap"]
              & df["lap_duration"].notna() & ~df["is_post_race"]]
    df = df.join(free.groupby(["race", "lap_number"]).size().rename("field_n"),
                 on=["race", "lap_number"])
    df["field_n"] = df["field_n"].fillna(0)

    nxt = df.groupby(["race", "driver_number"]).shift(-1)
    cand = df["is_pit_in_lap"] & (df["is_neutral"] | nxt["is_neutral"].fillna(False).astype(bool))

    conditions = [
        df["lap_number"] <= 1,
        nxt["lap_number"] != df["lap_number"] + 1,
        ~nxt["is_pit_out_lap"].fillna(False).astype(bool),
        df["is_post_race"] | nxt["is_post_race"].fillna(False).astype(bool),
        df["is_red_flag"] | nxt["is_red_flag"].fillna(False).astype(bool),
        df["is_restart_lap"] | nxt["is_restart_lap"].fillna(False).astype(bool),
        df["lap_duration"].isna() | nxt["lap_duration"].isna(),
        (df["field_n"] < MIN_FIELD) | (nxt["field_n"] < MIN_FIELD),
    ]
    reasons = ["lap1", "no_next_lap", "next_not_outlap", "post_race", "red_flag",
               "restart", "no_lap_time", "small_field"]
    df["reason"] = np.select(conditions, reasons, default="kept")

    c = df[cand]
    print("CANDIDATE NEUTRAL STOPS and where each one ends up")
    print(pd.crosstab(c["race"], c["reason"]).to_string())

    print("\nSINGAPORE: stops with an SC flag, in-lap number and cars left in the field")
    sg = c[(c["race"] == "2023_singapore") & c["is_sc"]]
    print(sg.groupby("lap_number").agg(
        stops=("driver_number", "size"), field_n=("field_n", "min")).to_string())