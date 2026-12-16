import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.clean import PROCESSED_DIR
from pitwall.neutral_params import build_params, sc_pit_costs

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)

    p = build_params()
    labels = ["1-5", "6-15", "16-30", "31-45", "46+"]
    rows = []
    for cond in ("dry", "wet"):
        for kind in ("SC", "VSC", "RED"):
            for lab, b in zip(labels, p[cond][kind]["per_band"]):
                rows.append({"cond": cond, "kind": kind, "band": lab, "n": b["n"],
                             "per100": round(100 * b["per_lap"], 2)})
    t = pd.DataFrame(rows)
    print("EVENTS PER 100 RACE LAPS, by leader-lap band (exposure counted from real race lengths)")
    print(t.pivot(index=["cond", "kind"], columns="band", values="per100")[labels].to_string())
    print("\nEVENT COUNTS BEHIND EACH CELL")
    print(t.pivot(index=["cond", "kind"], columns="band", values="n")[labels].to_string())

    tg = pd.read_parquet(PROCESSED_DIR / "laps_tagged_all.parquet")
    print("\nSC LAP SPAN in our own tagged races (laps flagged safety car, any driver)")
    print(tg[tg["is_sc"]].groupby("race")["lap_number"].agg(["min", "max"]).to_string())

    stops = sc_pit_costs()
    s = (stops.groupby("status")["loss"]
         .agg(n="size", median="median",
              p25=lambda x: x.quantile(0.25), p75=lambda x: x.quantile(0.75),
              min="min", max="max").round(1))
    print("\nPIT STOP COST vs the non-pitting field (in-lap + out-lap)")
    print(s.to_string())
    print("\nSTOPS PER RACE AND STATUS")
    print(stops.groupby(["race", "status"]).size().unstack(fill_value=0).to_string())
    print("\nALL SC / VSC STOPS")
    print(stops[stops["status"] != "GREEN"].sort_values(["status", "loss"]).to_string(index=False))