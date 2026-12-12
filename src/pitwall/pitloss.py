"""Pit-stop time loss per race, measured under green-flag running,
then summarised into a table the simulator can use."""
import json

import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.ingest import load_race_config

N_REF = 3                       # clean laps before the in-lap / after the out-lap used as reference
LOSS_MIN, LOSS_MAX = 10.0, 40.0  # stops outside this range are treated as abnormal
SHRINK_K = 5                    # weight on a race's own median = n / (n + SHRINK_K)


def pit_stops(df_race: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for drv, g in df_race.sort_values("lap_number").groupby("driver_number"):
        g = g.set_index("lap_number")
        for lap in g.index[g["is_pit_in_lap"]]:
            nxt = lap + 1
            if nxt not in g.index:
                continue
            a, b = g.loc[lap], g.loc[nxt]
            if not (a["regime"] == "pit" and b["regime"] == "pit"):
                continue                      # not a plain green-flag stop
            if pd.isna(a["lap_duration"]) or pd.isna(b["lap_duration"]):
                continue
            before = g.loc[(g.index < lap) & g["is_clean_dry_lap"], "lap_duration"].tail(N_REF)
            after = g.loc[(g.index > nxt) & g["is_clean_dry_lap"], "lap_duration"].head(N_REF)
            if len(before) < 2 or len(after) < 2:
                continue
            ref = float(np.median(np.concatenate([before.to_numpy(), after.to_numpy()])))
            rows.append({
                "race": a["race"],
                "driver": a["name_acronym"],
                "in_lap": int(lap),
                "tyre_age_in": a["tyre_age"],
                "compound_in": a["compound"],
                "compound_out": b["compound"],
                "ref_pace": round(ref, 3),
                "loss": round(float(a["lap_duration"] + b["lap_duration"] - 2 * ref), 3),
            })
    return pd.DataFrame(rows)


def measure_all():
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    stops = pd.concat([pit_stops(d) for _, d in df.groupby("race")], ignore_index=True)
    stops.to_parquet(PROCESSED_DIR / "pit_stops.parquet", index=False)
    summary = (stops.groupby("race")["loss"]
               .agg(n="size", median="median",
                    p25=lambda s: s.quantile(0.25),
                    p75=lambda s: s.quantile(0.75),
                    min="min", max="max")
               .round(2))
    return stops, summary


def finalize_pit_loss():
    """Final pit-loss table: outliers dropped, thin races shrunk toward the pooled median."""
    stops = pd.read_parquet(PROCESSED_DIR / "pit_stops.parquet")
    ok = stops[(stops["loss"] >= LOSS_MIN) & (stops["loss"] <= LOSS_MAX)].copy()
    dropped = stops[~stops.index.isin(ok.index)]

    pooled = float(ok["loss"].median())
    race_median = ok.groupby("race")["loss"].median()

    # noise: how far single stops fall from their own race's median (robust, MAD-based)
    resid = ok["loss"] - ok["race"].map(race_median)
    sigma = float(1.4826 * (resid - resid.median()).abs().median())

    rows = []
    for race in [r["label"] for r in load_race_config()]:
        n = int((ok["race"] == race).sum())
        w = n / (n + SHRINK_K)
        raw = float(race_median[race]) if n > 0 else np.nan
        used = pooled if n == 0 else w * raw + (1 - w) * pooled
        rows.append({"race": race, "n": n, "raw_median": round(raw, 2) if n else None,
                     "weight": round(w, 2), "used": round(used, 2)})
    table = pd.DataFrame(rows)

    out = {
        "pooled_median": round(pooled, 3),
        "sigma": round(sigma, 3),
        "n_stops_used": int(len(ok)),
        "n_stops_dropped": int(len(dropped)),
        "per_race": {r["race"]: r["used"] for r in rows},
    }
    with open(PROCESSED_DIR / "pit_loss.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return table, out, dropped