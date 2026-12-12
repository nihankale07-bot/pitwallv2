"""Add regime tags to cleaned laps: post-race, lap 1, red flag, safety car, VSC,
restart, wet, pit, missing data. Laps that survive every rule are dry candidates."""
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR, _read, _to_utc
from pitwall.ingest import load_race_config

WET_COMPOUNDS = {"INTERMEDIATE", "WET"}
DRY_COMPOUNDS = {"SOFT", "MEDIUM", "HARD"}
RAIN_WINDOW = 5          # look at the last 5 weather readings (about 5 minutes)
RAIN_MIN_HITS = 3        # rain counts only if at least 3 of them show rain
DRY_AFTER_RAIN_MIN = 30  # minutes after the last rain event before laps count as dry
# order matters: the first matching rule gives the lap its label
REGIMES = ["post_race", "lap1", "red_flag", "safety_car", "vsc",
           "restart", "wet", "pit", "missing_data", "dry_candidate"]


def _asof_attach(laps, right, time_col, right_time_col, cols):
    """Latest row of `right` at or before laps[time_col]. Indexed like laps."""
    left = laps[[time_col]].dropna().copy()
    left["row_id"] = left.index
    left = left.sort_values(time_col)
    right = right.sort_values(right_time_col)[[right_time_col] + cols]
    m = pd.merge_asof(left, right, left_on=time_col, right_on=right_time_col,
                      direction="backward")
    return m.set_index("row_id")[cols]


def _neutral_intervals(rc, race_end):
    """Turn race-control messages into (kind, start, end) intervals.
    kind is SC, VSC or RED."""
    msg = rc["message"].astype(str).str.upper()
    flg = rc["flag"].astype(str).str.upper()
    events = []
    for t, m, f in zip(rc["t"], msg, flg):
        if "VIRTUAL SAFETY CAR DEPLOYED" in m:      # check VIRTUAL first
            events.append((t, "VSC", "start"))
        elif "VIRTUAL SAFETY CAR ENDING" in m:
            events.append((t, "VSC", "end"))
        elif "SAFETY CAR DEPLOYED" in m:
            events.append((t, "SC", "start"))
        elif "SAFETY CAR IN THIS LAP" in m:
            events.append((t, "SC", "end"))
        elif f == "RED":
            events.append((t, "RED", "start"))
        elif "RACE WILL RESUME" in m:
            events.append((t, "RED", "resume"))
    events.sort(key=lambda e: e[0])

    intervals, open_, last_resume = [], {}, None
    for t, kind, what in events:
        if kind == "RED" and what == "resume":
            if "RED" in open_:
                last_resume = t                     # the red flag ends at the LAST resume message
            continue
        if "RED" in open_ and last_resume is not None:
            intervals.append(("RED", open_.pop("RED"), last_resume))   # red flag is over
            last_resume = None
        if what == "start":
            if kind == "RED":
                for k in ("SC", "VSC"):             # a red flag ends any open SC/VSC
                    if k in open_:
                        intervals.append((k, open_.pop(k), t))
                if "RED" not in open_:
                    open_["RED"] = t
            elif kind not in open_:
                open_[kind] = t
        elif what == "end" and kind in open_:
            intervals.append((kind, open_.pop(kind), t))

    for kind, start in open_.items():               # still open at the end of the race
        end = last_resume if (kind == "RED" and last_resume is not None) else race_end
        intervals.append((kind, start, end))
    return intervals


def tag_race(label: str):
    cfg = {r["label"]: r for r in load_race_config()}[label]
    laps = pd.read_parquet(PROCESSED_DIR / label / "laps_clean.parquet")
    laps = laps.sort_values(["driver_number", "lap_number"]).reset_index(drop=True)
    for c in ["date_start", "lap_end_time"]:
        laps[c] = laps[c].dt.as_unit("ns")

    weather = _read(label, "weather")
    rc = _read(label, "race_control")
    rc["t"] = _to_utc(rc["date"])
    rc["lap_number"] = pd.to_numeric(rc["lap_number"], errors="coerce")

    # --- weather: a "rain event" needs 3 of the last 5 readings to show rain ---
    weather["date"] = _to_utc(weather["date"])
    for c in ["rainfall", "track_temperature", "air_temperature"]:
        weather[c] = pd.to_numeric(weather[c], errors="coerce")
    weather["rainfall"] = weather["rainfall"].fillna(0)
    weather = weather.sort_values("date").reset_index(drop=True)
    hits = (weather["rainfall"] > 0).astype(int)
    weather["rain_event"] = (hits.rolling(RAIN_WINDOW, min_periods=1).sum()
                             >= RAIN_MIN_HITS).astype(int)

    wx = _asof_attach(laps, weather, "date_start", "date",
                      ["rain_event", "track_temperature", "air_temperature"])
    laps["rain_event"] = wx["rain_event"]
    laps["track_temp"] = wx["track_temperature"]
    laps["air_temp"] = wx["air_temperature"]

    ev = weather.loc[weather["rain_event"] == 1, ["date"]].copy()
    if ev.empty:
        laps["mins_since_rain"] = np.nan
    else:
        ev["last_rain_time"] = ev["date"]
        lr = _asof_attach(laps, ev, "date_start", "date", ["last_rain_time"])
        laps["mins_since_rain"] = (
            laps["date_start"] - lr["last_rain_time"]).dt.total_seconds() / 60

    # --- race length and post-race laps ---
    flag = rc["flag"].astype(str).str.upper()
    cheq = rc[flag == "CHEQUERED"]
    chequered_found = not cheq.empty
    race_laps = cheq["lap_number"].max() if chequered_found else np.nan
    if pd.isna(race_laps):
        race_laps = cfg.get("race_laps", np.nan)    # fallback from races.yaml
    if pd.isna(race_laps):
        raise ValueError(f"{label}: no chequered flag found, set race_laps in races.yaml")
    race_laps = int(race_laps)
    by_time = laps["date_start"] >= cheq["t"].min() if chequered_found else False
    laps["is_post_race"] = (laps["lap_number"] > race_laps) | by_time

    # --- safety car / VSC / red flag ---
    race_end = cheq["t"].min() if chequered_found else laps["lap_end_time"].max()
    intervals = _neutral_intervals(rc, race_end)
    lap_end = laps["lap_end_time"].fillna(laps["date_start"] + pd.Timedelta(seconds=120))
    laps["is_red_flag"] = False
    laps["is_sc"] = False
    laps["is_vsc"] = False
    col_of = {"RED": "is_red_flag", "SC": "is_sc", "VSC": "is_vsc"}
    for kind, start, end in intervals:
        overlaps = (laps["date_start"] < end) & (lap_end > start)
        laps[col_of[kind]] = laps[col_of[kind]] | overlaps
    laps["is_neutralised"] = laps["is_red_flag"] | laps["is_sc"] | laps["is_vsc"]
    prev_neutral = laps.groupby("driver_number")["is_neutralised"].shift(1, fill_value=False)
    laps["is_restart_lap"] = prev_neutral.astype(bool) & ~laps["is_neutralised"]

    # --- simple tags ---
    laps["is_lap1"] = laps["lap_number"] == 1
    laps["has_lap_time"] = laps["lap_duration"].notna()
    laps["has_dry_compound"] = laps["compound"].isin(DRY_COMPOUNDS)
    laps["is_wet_tyre"] = laps["compound"].isin(WET_COMPOUNDS)
    laps["is_raining"] = laps["rain_event"].fillna(0) > 0
    laps["is_recent_rain"] = laps["mins_since_rain"] < DRY_AFTER_RAIN_MIN   # NaN -> False
    laps["is_wet_regime"] = laps["is_wet_tyre"] | laps["is_raining"] | laps["is_recent_rain"]
    laps["is_pit_lap"] = laps["is_pit_in_lap"] | laps["is_pit_out_lap"]

    conditions = [
        laps["is_post_race"],
        laps["is_lap1"],
        laps["is_red_flag"],
        laps["is_sc"],
        laps["is_vsc"],
        laps["is_restart_lap"],
        laps["is_wet_regime"],
        laps["is_pit_lap"],
        ~laps["has_lap_time"] | ~laps["has_dry_compound"],
    ]
    laps["regime"] = np.select(conditions, REGIMES[:-1], default="dry_candidate")
    laps["is_candidate_dry_lap"] = laps["regime"] == "dry_candidate"

    qc = {
        "race": label,
        "race_laps": race_laps,
        "chequered": chequered_found,
        "n_sc": sum(k == "SC" for k, _, _ in intervals),
        "n_vsc": sum(k == "VSC" for k, _, _ in intervals),
        "n_red": sum(k == "RED" for k, _, _ in intervals),
    }
    for r in REGIMES:
        qc[r] = int((laps["regime"] == r).sum())
    return laps, qc


def tag_all() -> pd.DataFrame:
    frames, qc_rows = [], []
    for race in load_race_config():
        label = race["label"]
        try:
            df, qc = tag_race(label)
        except Exception as e:
            print(f"FAILED {label}: {e!r}")
            continue
        df.to_parquet(PROCESSED_DIR / label / "laps_tagged.parquet", index=False)
        frames.append(df)
        qc_rows.append(qc)
        print(f"{label}: tagged {df.shape}")
    if frames:
        pd.concat(frames, ignore_index=True).to_parquet(
            PROCESSED_DIR / "laps_tagged_all.parquet", index=False)
    return pd.DataFrame(qc_rows)