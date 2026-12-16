import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.neutral_params import sc_pit_costs


def summary(stops):
    return (stops.groupby("status")["loss"]
            .agg(n="size", median="median",
                 p25=lambda x: x.quantile(0.25), p75=lambda x: x.quantile(0.75),
                 min="min", max="max").round(1))


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)

    results = {}
    for mf in (5, 3, 2):
        results[mf] = sc_pit_costs(min_field=mf, save=False)
        print(f"\n=== minimum cars on track = {mf} ===")
        print(summary(results[mf]).to_string())

    print("\nMEDIAN LOSS BY SETTING")
    med = pd.DataFrame({mf: results[mf].groupby("status")["loss"].median()
                        for mf in results}).round(1)
    print(med.to_string())

    s = results[2]
    print("\nSTOPS PER RACE AND STATUS (minimum 2)")
    print(s.groupby(["race", "status"]).size().unstack(fill_value=0).to_string())

    print("\nMEDIAN LOSS PER RACE AND STATUS (minimum 2)")
    print(s.groupby(["race", "status"])["loss"].median().unstack().round(1).to_string())

    print("\nSINGAPORE SAFETY-CAR STOPS (minimum 2)")
    sg = s[(s["race"] == "2023_singapore") & (s["status"] == "SC")]
    print(sg.sort_values("loss").to_string(index=False))