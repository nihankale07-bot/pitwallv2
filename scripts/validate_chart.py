import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.clean import PROCESSED_DIR
from pitwall.ingest import load_race_config
from pitwall.replay import RaceData, lap_chart

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    tagged = pd.read_parquet(PROCESSED_DIR / "laps_tagged_all.parquet")
    n_last = tagged[~tagged["is_post_race"]].groupby("race")["lap_number"].max()

    rows = []
    for race in [r["label"] for r in load_race_config()]:
        d = RaceData.load(race)
        ch = lap_chart(d, d.laps["lap_end_time"].max())
        n = int(n_last[race])
        last = ch[ch["lap_number"] == n].copy()
        final = (d.positions.groupby("driver_number").tail(1)
                 .set_index("driver_number")["position"])
        last["final_pos"] = last["driver_number"].map(final)
        last["final_rank"] = last["final_pos"].rank(method="first")
        mism = last[last["cross_order"] != last["final_rank"]]
        rows.append({"race": race, "final_lap": n, "crossed": len(last),
                     "order_mismatches": len(mism),
                     "who": ",".join(mism["name_acronym"].astype(str))})
    print(pd.DataFrame(rows).to_string(index=False))

    d = RaceData.load("2024_bahrain")
    ch = lap_chart(d, d.laps["lap_end_time"].max())
    print("\nBAHRAIN lap-chart after lap 20")
    print(ch[ch["lap_number"] == 20][["cross_order", "name_acronym", "gap_to_first",
                                        "interval_ahead"]].round(3).to_string(index=False))