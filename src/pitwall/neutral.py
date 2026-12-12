"""Study of neutralisations (safety car, VSC, red flag) across many races.
Needs only race_control and weather, so it is cheap to download."""
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR, _to_utc
from pitwall.ingest import RAW_DIR, _get, load_race_config
from pitwall.tag import _neutral_intervals

STUDY_DIR = RAW_DIR / "_neutral_study"
YEARS = [2023, 2024, 2025]
WET_SHARE = 0.10   # wet race: at least 10% of in-session weather readings show rain
BANDS = [0, 5, 15, 30, 45, 200]
BAND_LABELS = ["1-5", "6-15", "16-30", "31-45", "46+"]


def fetch_study():
    """Download race_control + weather for every race session (restartable)."""
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    frames = [_get("sessions", year=y, session_name="Race") for y in YEARS]
    sessions = pd.concat(frames, ignore_index=True)
    if "is_cancelled" in sessions.columns:
        sessions = sessions[~sessions["is_cancelled"].fillna(False).astype(bool)]
    sessions = sessions.sort_values("date_start").reset_index(drop=True)
    sessions.to_parquet(STUDY_DIR / "sessions.parquet", index=False)
    print("race sessions:", len(sessions))

    problems = []
    for i, s in sessions.iterrows():
        key = int(s["session_key"])
        for table in ("race_control", "weather"):
            path = STUDY_DIR / f"{table}_{key}.parquet"
            if path.exists():
                continue
            try:
                df = _get(table, session_key=key)
            except Exception as e:
                problems.append((key, table, repr(e)))
                continue
            if df.empty:
                problems.append((key, table, "empty"))
                continue
            df.to_parquet(path, index=False)
        print(f"{i + 1}/{len(sessions)}  {s['year']}  {s['location']}")
    print("problems:", problems if problems else "none")
    return problems


def _lap_at(lapmap, t):
    """Leader lap number shown by the latest race-control message at or before t."""
    i = lapmap["t"].searchsorted(t, side="right") - 1
    return 1 if i < 0 else int(lapmap["lap_number"].iloc[i])


def build_events():
    sessions = pd.read_parquet(STUDY_DIR / "sessions.parquet")
    race_rows, event_rows = [], []
    for _, s in sessions.iterrows():
        key = int(s["session_key"])
        p_rc = STUDY_DIR / f"race_control_{key}.parquet"
        p_wx = STUDY_DIR / f"weather_{key}.parquet"
        if not (p_rc.exists() and p_wx.exists()):
            continue
        rc = pd.read_parquet(p_rc)
        wx = pd.read_parquet(p_wx)
        for col in ("flag", "message", "lap_number"):
            if col not in rc.columns:
                rc[col] = np.nan
        rc["t"] = _to_utc(rc["date"])
        rc["lap_number"] = pd.to_numeric(rc["lap_number"], errors="coerce")
        rc = rc.sort_values("t", kind="stable").reset_index(drop=True)
        wx["date"] = _to_utc(wx["date"])
        wx["rainfall"] = pd.to_numeric(wx["rainfall"], errors="coerce").fillna(0)

        t01 = _to_utc(pd.Series([s["date_start"], s["date_end"]]))
        t0, t1 = t01.iloc[0], t01.iloc[1]
        inside = wx[(wx["date"] >= t0) & (wx["date"] <= t1)]
        wet_share = float((inside["rainfall"] > 0).mean()) if len(inside) else np.nan
        wet = bool(wet_share >= WET_SHARE) if not np.isnan(wet_share) else False

        lapmap = rc.dropna(subset=["lap_number"])[["t", "lap_number"]].reset_index(drop=True)
        race_laps = int(lapmap["lap_number"].max()) if len(lapmap) else np.nan
        cheq = rc.loc[rc["flag"].astype(str).str.upper() == "CHEQUERED", "t"]
        race_end = cheq.min() if len(cheq) else t1

        intervals = _neutral_intervals(rc, race_end)
        for kind, a, b in intervals:
            sl, el = _lap_at(lapmap, a), _lap_at(lapmap, b)
            event_rows.append({
                "session_key": key, "year": int(s["year"]), "location": s["location"],
                "kind": kind, "start_lap": sl, "end_lap": max(el, sl),
                "minutes": round((b - a).total_seconds() / 60, 2), "wet": wet})
        race_rows.append({
            "session_key": key, "year": int(s["year"]), "location": s["location"],
            "race_laps": race_laps, "wet_share": round(wet_share, 3), "wet": wet,
            "n_sc": sum(k == "SC" for k, _, _ in intervals),
            "n_vsc": sum(k == "VSC" for k, _, _ in intervals),
            "n_red": sum(k == "RED" for k, _, _ in intervals)})

    races, events = pd.DataFrame(race_rows), pd.DataFrame(event_rows)
    races.to_parquet(PROCESSED_DIR / "neutral_races.parquet", index=False)
    events.to_parquet(PROCESSED_DIR / "neutral_events.parquet", index=False)
    return races, events


def summarise(races, events):
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)

    bad = int(races["race_laps"].isna().sum())
    races = races.dropna(subset=["race_laps"])
    print(f"RACES used: {len(races)}  (skipped, no lap numbers: {bad})")
    print(races.groupby("year")["wet"].agg(races="size", wet="sum").to_string())

    print("\nRATES (events per 100 racing laps, and number of races with at least one)")
    rows = []
    for wet, g in races.groupby("wet"):
        laps = float(g["race_laps"].sum())
        row = {"condition": "wet" if wet else "dry", "races": len(g), "laps": int(laps)}
        for k, col in [("SC", "n_sc"), ("VSC", "n_vsc"), ("RED", "n_red")]:
            n = int(g[col].sum())
            row[f"{k}_events"] = n
            row[f"{k}_races"] = int((g[col] > 0).sum())
            row[f"{k}_per100"] = round(100 * n / laps, 2)
        rows.append(row)
    print(pd.DataFrame(rows).to_string(index=False))

    ev = events.copy()
    ev["laps_long"] = ev["end_lap"] - ev["start_lap"]
    print("\nWHEN THEY START (leader lap band) - dry and wet separately")
    band = pd.cut(ev["start_lap"], BANDS, labels=BAND_LABELS)
    print(pd.crosstab([ev["wet"], ev["kind"]], band).to_string())

    print("\nHOW LONG THEY LAST")
    print(ev.groupby("kind").agg(
        n=("minutes", "size"),
        median_min=("minutes", "median"),
        p25_min=("minutes", lambda s: s.quantile(0.25)),
        p75_min=("minutes", lambda s: s.quantile(0.75)),
        median_laps=("laps_long", "median")).round(1).to_string())

    cfg = {r["session_key"]: r["label"] for r in load_race_config()}
    chk = races[races["session_key"].isin(cfg)].copy()
    chk["label"] = chk["session_key"].map(cfg)
    print("\nCROSS-CHECK against the 11 races we already tagged")
    print(chk[["label", "n_sc", "n_vsc", "n_red", "wet_share", "wet"]].to_string(index=False))