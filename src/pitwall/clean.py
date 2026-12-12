"""Clean raw OpenF1 tables into one tidy laps table per race."""
import pandas as pd

from pitwall.ingest import PROJECT_ROOT, RAW_DIR, load_race_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"


def _read(label: str, table: str) -> pd.DataFrame:
    return pd.read_parquet(RAW_DIR / label / f"{table}.parquet")


def _to_utc(s: pd.Series) -> pd.Series:
    """Parse ISO timestamps (mixed formats ok) to tz-aware UTC, ns resolution."""
    return pd.to_datetime(s, utc=True, format="ISO8601").dt.as_unit("ns")


def _asof_position(laps: pd.DataFrame, positions: pd.DataFrame, time_col: str) -> pd.Series:
    """Latest known position of each driver at laps[time_col] (as-of, backward)."""
    left = laps[["driver_number", time_col]].dropna(subset=[time_col]).copy()
    left["row_id"] = left.index          # remember which lap each row came from
    left = left.sort_values(time_col)    # merge_asof needs both sides sorted by time
    right = (positions[["date", "driver_number", "position"]]
             .sort_values("date", kind="stable"))
    merged = pd.merge_asof(
        left, right,
        left_on=time_col, right_on="date",
        by="driver_number",              # match within each driver only
        direction="backward",            # only look at the past, never the future
    )
    return merged.set_index("row_id")["position"]


def _add_tyre_info(laps: pd.DataFrame, stints: pd.DataFrame):
    """Find stint, compound and tyre age for every lap."""
    s = stints.copy()
    for c in ["stint_number", "lap_start", "lap_end", "tyre_age_at_start"]:
        s[c] = pd.to_numeric(s[c], errors="coerce")

    # a stint with no lap_end runs to the driver's last lap
    last_lap = (laps.groupby("driver_number")["lap_number"].max()
                .rename("driver_last_lap").reset_index())
    s = s.merge(last_lap, on="driver_number", how="left")
    s["lap_end"] = s["lap_end"].fillna(s["driver_last_lap"])

    m = (laps[["driver_number", "lap_number"]].assign(row_id=laps.index)
         .merge(s[["driver_number", "stint_number", "lap_start", "lap_end",
                   "compound", "tyre_age_at_start"]],
                on="driver_number", how="inner"))
    m = m[(m["lap_number"] >= m["lap_start"]) & (m["lap_number"] <= m["lap_end"])]

    n_overlaps = int(m.duplicated("row_id").sum())   # laps matching 2+ stints
    m = (m.sort_values(["row_id", "stint_number"])
          .drop_duplicates("row_id", keep="last"))   # newer stint wins

    m["tyre_age"] = m["tyre_age_at_start"] + (m["lap_number"] - m["lap_start"])
    m = m.set_index("row_id")
    return m[["stint_number", "compound", "tyre_age"]], n_overlaps


def clean_race(label: str):
    """Return (clean laps DataFrame, QC dict) for one race."""
    laps = _read(label, "laps")
    stints = _read(label, "stints")
    positions = _read(label, "position")
    pit = _read(label, "pit")
    drivers = _read(label, "drivers")

    # --- types and dates ---
    for df in (laps, stints, positions, pit, drivers):
        df["driver_number"] = df["driver_number"].astype("int64")
    laps["date_start"] = _to_utc(laps["date_start"])
    positions["date"] = _to_utc(positions["date"])
    positions["position"] = pd.to_numeric(positions["position"], errors="coerce")
    laps["lap_duration"] = pd.to_numeric(laps["lap_duration"], errors="coerce")

    laps = laps.sort_values(["driver_number", "lap_number"]).reset_index(drop=True)

    # --- lap end time ---
    own_end = laps["date_start"] + pd.to_timedelta(laps["lap_duration"], unit="s")
    g = laps.groupby("driver_number")
    next_start = g["date_start"].shift(-1)
    next_is_consecutive = g["lap_number"].shift(-1) == laps["lap_number"] + 1
    laps["lap_end_time"] = own_end.where(own_end.notna(),
                                         next_start.where(next_is_consecutive))
    laps["lap_end_time"] = laps["lap_end_time"].dt.as_unit("ns")

    # --- pit flags ---
    laps["is_pit_out_lap"] = laps["is_pit_out_lap"].fillna(False).astype(bool)
    laps["is_pit_in_lap"] = laps.groupby("driver_number")["is_pit_out_lap"].shift(
        -1, fill_value=False).astype(bool)

    # --- positions (as-of) ---
    laps["pos_start"] = _asof_position(laps, positions, "date_start")
    laps["pos_end"] = _asof_position(laps, positions, "lap_end_time")
    laps["pos_start"] = laps["pos_start"].astype("Int64")
    laps["pos_end"] = laps["pos_end"].astype("Int64")

    # --- tyres ---
    tyre, n_overlaps = _add_tyre_info(laps, stints)
    laps = laps.join(tyre)

    # --- driver names ---
    drv = drivers[["driver_number", "name_acronym", "team_name"]].drop_duplicates("driver_number")
    laps = laps.merge(drv, on="driver_number", how="left")
    laps.insert(0, "race", label)

    cols = ["race", "driver_number", "name_acronym", "team_name", "lap_number",
            "date_start", "lap_end_time", "lap_duration",
            "duration_sector_1", "duration_sector_2", "duration_sector_3",
            "i1_speed", "i2_speed", "st_speed",
            "is_pit_out_lap", "is_pit_in_lap",
            "stint_number", "compound", "tyre_age", "pos_start", "pos_end"]
    laps = laps[[c for c in cols if c in laps.columns]]

    qc = {
        "race": label,
        "rows": len(laps),
        "drivers": laps["driver_number"].nunique(),
        "max_lap": int(laps["lap_number"].max()),
        "dup_driver_laps": int(laps.duplicated(["driver_number", "lap_number"]).sum()),
        "no_lap_duration": int(laps["lap_duration"].isna().sum()),
        "no_lap_end": int(laps["lap_end_time"].isna().sum()),
        "no_stint": int(laps["compound"].isna().sum()),
        "stint_overlaps": n_overlaps,
        "no_tyre_age": int(laps["tyre_age"].isna().sum()),
        "no_pos_start": int(laps["pos_start"].isna().sum()),
        "no_pos_end": int(laps["pos_end"].isna().sum()),
        "in_laps": int(laps["is_pit_in_lap"].sum()),
        "pit_rows": len(pit),
    }
    return laps, qc


def clean_all() -> pd.DataFrame:
    """Clean every race in races.yaml. Returns the QC table."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frames, qc_rows = [], []
    for race in load_race_config():
        label = race["label"]
        if not (RAW_DIR / label / "_DONE").exists():
            print(f"{label}: raw data missing, skipped")
            continue
        try:
            df, qc = clean_race(label)
        except Exception as e:
            print(f"FAILED {label}: {e!r}")
            continue
        out = PROCESSED_DIR / label
        out.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out / "laps_clean.parquet", index=False)
        frames.append(df)
        qc_rows.append(qc)
        print(f"{label}: cleaned {df.shape}")
    if frames:
        pd.concat(frames, ignore_index=True).to_parquet(
            PROCESSED_DIR / "laps_all.parquet", index=False)
    return pd.DataFrame(qc_rows)