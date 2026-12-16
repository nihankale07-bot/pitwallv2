"""Freeze the neutralisation parameters the simulator will use, and measure
what a pit stop costs under a safety car / VSC."""
import json

import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR

BANDS = [(1, 5), (6, 15), (16, 30), (31, 45), (46, 999)]
SKIP_RACES = {"2024_brazil", "2024_britain"}     # wet races
PARAMS_PATH = PROCESSED_DIR / "neutral_params.json"
MIN_FIELD = 5                                    # cars needed to define a field pace


def _exposure(race_laps: pd.Series, lo: int, hi: int) -> float:
    """Number of race laps (summed over races) that fall inside [lo, hi]."""
    top = np.minimum(race_laps, hi)
    return float(np.clip(top - lo + 1, 0, None).sum())


def build_params() -> dict:
    races = pd.read_parquet(PROCESSED_DIR / "neutral_races.parquet").dropna(subset=["race_laps"])
    events = pd.read_parquet(PROCESSED_DIR / "neutral_events.parquet")
    out = {"bands": [list(b) for b in BANDS], "dry": {}, "wet": {}, "durations": {}, "counts": {}}

    for wet in (False, True):
        key = "wet" if wet else "dry"
        r = races[races["wet"] == wet]
        e = events[events["wet"] == wet]
        total_laps = float(r["race_laps"].sum())
        out["counts"][key] = {"races": int(len(r)), "laps": int(total_laps)}
        for kind in ("SC", "VSC", "RED"):
            ek = e[e["kind"] == kind]
            per_band = []
            for lo, hi in BANDS:
                n = int(((ek["start_lap"] >= lo) & (ek["start_lap"] <= hi)).sum())
                exp = _exposure(r["race_laps"], lo, hi)
                per_band.append({"n": n, "exposure": exp,
                                 "per_lap": n / exp if exp else 0.0})
            out[key][kind] = {"per_band": per_band, "n": int(len(ek)),
                              "overall_per_lap": len(ek) / total_laps}

    ev = events.copy()
    ev["leader_laps"] = ev["end_lap"] - ev["start_lap"]
    for kind in ("SC", "VSC", "RED"):
        k = ev[ev["kind"] == kind]
        out["durations"][kind] = {"minutes": k["minutes"].round(2).tolist(),
                                  "leader_laps": k["leader_laps"].astype(int).tolist()}
    with open(PARAMS_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


def sc_pit_costs(min_field: int = MIN_FIELD, save: bool = True) -> pd.DataFrame:
    """Cost of each plain stop (in-lap + out-lap) against the pace of the non-pitting field."""
    df = pd.read_parquet(PROCESSED_DIR / "laps_tagged_all.parquet")
    df = df[~df["race"].isin(SKIP_RACES)].sort_values(["race", "driver_number", "lap_number"]).copy()
    df["is_neutral"] = df["is_sc"] | df["is_vsc"]

    free = df[~df["is_pit_in_lap"] & ~df["is_pit_out_lap"]
              & df["lap_duration"].notna() & ~df["is_post_race"]]
    grp = free.groupby(["race", "lap_number"])["lap_duration"]
    field = pd.DataFrame({"field_pace": grp.median(), "field_n": grp.size()})
    df = df.join(field, on=["race", "lap_number"])
    df.loc[df["field_n"] < min_field, "field_pace"] = np.nan

    rows = []
    for (race, drv), g in df.groupby(["race", "driver_number"]):
        g = g.set_index("lap_number")
        for lap in g.index[g["is_pit_in_lap"]]:
            nxt = lap + 1
            if lap <= 1 or nxt not in g.index:
                continue
            a, b = g.loc[lap], g.loc[nxt]
            if not b["is_pit_out_lap"] or a["is_post_race"] or b["is_post_race"]:
                continue
            if a["is_red_flag"] or b["is_red_flag"]:
                continue
            if a["is_restart_lap"] or b["is_restart_lap"]:
                continue
            vals = [a["lap_duration"], b["lap_duration"], a["field_pace"], b["field_pace"]]
            if any(pd.isna(v) for v in vals):
                continue
            status = ("SC" if (a["is_sc"] or b["is_sc"]) else
                      "VSC" if (a["is_vsc"] or b["is_vsc"]) else "GREEN")
            rows.append({
                "race": race, "driver": a["name_acronym"], "in_lap": int(lap),
                "status": status,
                "both_laps_neutral": bool(a["is_neutral"] and b["is_neutral"]),
                "loss": round(float(vals[0] + vals[1] - vals[2] - vals[3]), 2)})
    stops = pd.DataFrame(rows)
    if save:
        stops.to_parquet(PROCESSED_DIR / "pit_stops_neutral.parquet", index=False)
    return stops