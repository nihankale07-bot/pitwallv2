"""Replay engine: the state of a race at time T, using only what was known by T."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR, _read, _to_utc

# The ONLY lap columns the state may read. Anything not listed here is never used.
LAP_COLS = ["driver_number", "name_acronym", "team_name", "lap_number",
            "date_start", "lap_end_time", "lap_duration",
            "compound", "tyre_age", "stint_number", "is_pit_out_lap"]


@dataclass
class RaceData:
    race: str
    laps: pd.DataFrame
    positions: pd.DataFrame
    weather: pd.DataFrame
    rc: pd.DataFrame

    @classmethod
    def load(cls, race: str) -> "RaceData":
        laps = pd.read_parquet(PROCESSED_DIR / race / "laps_clean.parquet")[LAP_COLS].copy()
        laps["driver_number"] = laps["driver_number"].astype("int64")
        laps["date_start"] = laps["date_start"].dt.as_unit("ns")
        laps["lap_end_time"] = laps["lap_end_time"].dt.as_unit("ns")

        pos = _read(race, "position")
        pos["driver_number"] = pos["driver_number"].astype("int64")
        pos["date"] = _to_utc(pos["date"])
        pos["position"] = pd.to_numeric(pos["position"], errors="coerce")
        pos = (pos[["driver_number", "date", "position"]]
               .sort_values("date", kind="stable").reset_index(drop=True))

        wx = _read(race, "weather")
        wx["date"] = _to_utc(wx["date"])
        for c in ["rainfall", "track_temperature", "air_temperature"]:
            wx[c] = pd.to_numeric(wx[c], errors="coerce")
        wx = wx[["date", "rainfall", "track_temperature", "air_temperature"]] \
            .sort_values("date", kind="stable").reset_index(drop=True)

        rc = _read(race, "race_control")
        rc["t"] = _to_utc(rc["date"])
        rc["message"] = rc["message"].astype(str).str.upper()
        rc["flag"] = rc["flag"].astype(str).str.upper()
        rc = rc[["t", "flag", "message"]].sort_values("t", kind="stable").reset_index(drop=True)

        return cls(race, laps, pos, wx, rc)

    def truncated(self, T) -> "RaceData":
        """The same race as if the world ended at T: later rows are removed, and the
        end time / duration of any lap still in progress at T is erased."""
        T = pd.Timestamp(T)
        known = (self.laps["date_start"] <= T) | (self.laps["lap_end_time"] <= T)
        laps = self.laps[known].copy()
        late = laps["lap_end_time"] > T
        laps.loc[late, "lap_end_time"] = pd.NaT
        laps.loc[late, "lap_duration"] = np.nan
        return RaceData(self.race, laps,
                        self.positions[self.positions["date"] <= T].copy(),
                        self.weather[self.weather["date"] <= T].copy(),
                        self.rc[self.rc["t"] <= T].copy())


def track_status(rc: pd.DataFrame, T) -> str:
    """GREEN / VSC / SC / RED, replayed from race-control messages up to T."""
    s = {"RED": False, "SC": False, "VSC": False}
    for t, flag, msg in zip(rc["t"], rc["flag"], rc["message"]):
        if t > T:
            break
        if "VIRTUAL SAFETY CAR DEPLOYED" in msg:
            s["VSC"] = True
        elif "VIRTUAL SAFETY CAR ENDING" in msg:
            s["VSC"] = False
        elif "SAFETY CAR DEPLOYED" in msg:
            s["SC"] = True
        elif "SAFETY CAR IN THIS LAP" in msg:
            s["SC"] = False
        elif flag == "RED":
            s["RED"], s["SC"], s["VSC"] = True, False, False
        elif "RACE WILL RESUME" in msg and "PROCEDURE" in msg:
            s["RED"] = False                      # restart procedure announced
    return "RED" if s["RED"] else "SC" if s["SC"] else "VSC" if s["VSC"] else "GREEN"


def get_state(data: RaceData, T):
    """What the pitwall knows at time T. Returns (per-driver table, race-level dict)."""
    T = pd.Timestamp(T)
    laps = data.laps
    started = laps[laps["date_start"] <= T]
    done = started[started["lap_end_time"] <= T]          # NaT compares False

    last_done = (done.sort_values("lap_number").groupby("driver_number").tail(1)
                 .set_index("driver_number")[["lap_number", "lap_duration"]]
                 .rename(columns={"lap_number": "laps_done", "lap_duration": "last_lap_time"}))
    cur = (started.sort_values("date_start").groupby("driver_number").tail(1)
           .set_index("driver_number")[["name_acronym", "team_name", "lap_number", "compound",
                                        "tyre_age", "stint_number", "is_pit_out_lap"]]
           .rename(columns={"lap_number": "current_lap", "tyre_age": "tyre_age_at_lap_start"}))
    pos = (data.positions[data.positions["date"] <= T].sort_values("date", kind="stable")
           .groupby("driver_number").tail(1).set_index("driver_number")["position"])

    out = cur.join(last_done, how="left").join(pos.rename("position"), how="left")
    out["laps_done"] = out["laps_done"].fillna(0).astype(int)
    out["stops_made"] = (out["stint_number"] - 1).astype("Int64")
    out = out.reset_index().sort_values(["position", "driver_number"]).set_index("driver_number")

    wx = data.weather[data.weather["date"] <= T]
    last_wx = wx.iloc[-1] if len(wx) else None
    race = {
        "T": T,
        "leader_laps_done": int(out["laps_done"].max()) if len(out) else 0,
        "track_status": track_status(data.rc, T),
        "rainfall": float(last_wx["rainfall"]) if last_wx is not None else np.nan,
        "track_temp": float(last_wx["track_temperature"]) if last_wx is not None else np.nan,
        "air_temp": float(last_wx["air_temperature"]) if last_wx is not None else np.nan,
    }
    return out, race


def time_of_lap(data: RaceData, lap_number: int):
    """The moment the first car completes lap `lap_number` (the leader's lap end)."""
    t = data.laps.loc[data.laps["lap_number"] == lap_number, "lap_end_time"].dropna()
    return t.min() if len(t) else pd.NaT


def state_at_lap(data: RaceData, lap_number: int):
    return get_state(data, time_of_lap(data, lap_number))

def lap_chart(data: RaceData, T) -> pd.DataFrame:
    """Gaps after each completed lap, using only laps finished by T.
    One row per (lap, driver): crossing order, gap to the first car over the line,
    and interval to the car that crossed just before."""
    T = pd.Timestamp(T)
    done = data.laps.loc[data.laps["lap_end_time"] <= T,        # NaT compares False
                         ["driver_number", "name_acronym", "lap_number", "lap_end_time"]].copy()
    done = done.sort_values(["lap_number", "lap_end_time", "driver_number"])
    g = done.groupby("lap_number")["lap_end_time"]
    done["cross_order"] = done.groupby("lap_number").cumcount() + 1
    done["gap_to_first"] = (done["lap_end_time"] - g.transform("min")).dt.total_seconds()
    done["interval_ahead"] = g.diff().dt.total_seconds()
    return done.reset_index(drop=True)