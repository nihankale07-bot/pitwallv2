"""Dirty-air model: how much slower is a lap that starts close behind another car?"""
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.pace import fit_race

SKIP_RACES = {"2024_brazil", "2024_britain"}   # no clean laps / too few
BUCKETS = [("gap_lt05", 0.0, 0.5), ("gap_05_1", 0.5, 1.0), ("gap_1_15", 1.0, 1.5),
           ("gap_15_2", 1.5, 2.0), ("gap_2_3", 2.0, 3.0)]   # reference: 3 s or more / leading


def add_gap_ahead(df: pd.DataFrame) -> pd.DataFrame:
    """Gap (s) at the start line to the previous car to cross it, among cars with
    the same lap count. NaN = no car ahead (or lap 1)."""
    df = df.sort_values(["race", "lap_number", "date_start"]).copy()
    gap = df.groupby(["race", "lap_number"])["date_start"].diff().dt.total_seconds()
    df["gap_ahead_start"] = gap.where(df["lap_number"] > 1)
    return df


def estimate_traffic() -> pd.DataFrame:
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    df = add_gap_ahead(df)                        # gaps use ALL laps, before any filtering
    df.to_parquet(PROCESSED_DIR / "laps_with_gap.parquet", index=False)

    clean = df[df["is_clean_dry_lap"]].copy()
    cols = [b[0] for b in BUCKETS]
    for name, lo, hi in BUCKETS:
        clean[name] = ((clean["gap_ahead_start"] >= lo)
                       & (clean["gap_ahead_start"] < hi)).astype(float)

    rows = []
    for race, d in clean.groupby("race"):
        if race in SKIP_RACES:
            continue
        fit = fit_race(d, extra_cols=cols)
        row = {"race": race, "rank_ok": fit["rank_ok"], "n_laps": fit["n_laps"],
               "rmse": round(fit["rmse"], 3)}
        for c in cols:
            row[f"coef_{c}"] = round(fit[f"x_{c}"], 3)
            row[f"se_{c}"] = round(fit[f"se_x_{c}"], 3)
            row[f"n_{c}"] = int(d[c].sum())
        rows.append(row)
    return pd.DataFrame(rows).set_index("race")

def bucket_dummies(gap: pd.Series) -> pd.DataFrame:
    """0/1 columns for each gap bucket. NaN gap (leader / lap 1) -> all zeros (free air)."""
    out = pd.DataFrame(index=gap.index)
    for name, lo, hi in BUCKETS:
        out[name] = ((gap >= lo) & (gap < hi)).astype(float)
    return out