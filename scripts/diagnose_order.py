import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.clean import PROCESSED_DIR
from pitwall.replay import RaceData, lap_chart

CASES = {"2023_abudhabi": 58, "2024_brazil": 69}

if __name__ == "__main__":
    pd.set_option("display.width", 240)
    pd.set_option("display.max_columns", 30)

    laps_all = pd.read_parquet(PROCESSED_DIR / "laps_all.parquet")
    print("LAPS WITH NO date_start, per race:")
    print(laps_all[laps_all["date_start"].isna()].groupby("race").size().to_string())

    for race, n in CASES.items():
        d = RaceData.load(race)
        ch = lap_chart(d, d.laps["lap_end_time"].max())
        last = ch[ch["lap_number"] == n].copy()
        final = (d.positions.sort_values("date", kind="stable")
                 .groupby("driver_number").tail(1).set_index("driver_number"))
        last["final_pos"] = last["driver_number"].map(final["position"])
        last["pos_update_time"] = last["driver_number"].map(final["date"])
        cheq = d.rc.loc[d.rc["flag"] == "CHEQUERED", "t"].min()
        print(f"\n{race}: final lap {n}, chequered flag at {cheq}")
        print(last[["cross_order", "name_acronym", "lap_end_time", "gap_to_first",
                    "final_pos", "pos_update_time"]].to_string(index=False))