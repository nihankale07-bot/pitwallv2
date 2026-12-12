"""Pace-outlier filter: turns candidate dry laps into clean dry laps."""
import pandas as pd

from pitwall.clean import PROCESSED_DIR

WINDOW = 7          # laps in the rolling window (centred, same stint)
MIN_PERIODS = 3
REL_THRESH = 0.03   # flag laps more than 3% away from the local median pace


def add_clean_flag(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["race", "driver_number", "lap_number"]).reset_index(drop=True)
    cand_time = df["lap_duration"].where(df["is_candidate_dry_lap"])
    keys = [df["race"], df["driver_number"], df["stint_number"]]
    df["pace_ref"] = cand_time.groupby(keys, dropna=False).transform(
        lambda s: s.rolling(WINDOW, center=True, min_periods=MIN_PERIODS).median())
    df["pace_ratio"] = df["lap_duration"] / df["pace_ref"]
    df["is_pace_outlier"] = (df["is_candidate_dry_lap"]
                             & ((df["pace_ratio"] - 1).abs() > REL_THRESH))
    df["is_clean_dry_lap"] = (df["is_candidate_dry_lap"]
                              & ~df["is_pace_outlier"]
                              & df["pace_ref"].notna())
    return df


def build_clean_all() -> pd.DataFrame:
    df = pd.read_parquet(PROCESSED_DIR / "laps_tagged_all.parquet")
    df = add_clean_flag(df)
    df.to_parquet(PROCESSED_DIR / "laps_model_ready.parquet", index=False)
    return (df.groupby("race").agg(
        laps=("lap_number", "size"),
        dry_candidate=("is_candidate_dry_lap", "sum"),
        pace_outlier=("is_pace_outlier", "sum"),
        clean_dry=("is_clean_dry_lap", "sum"),
    ).reset_index())