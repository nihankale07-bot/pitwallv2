import pandas as pd
from pitwall.clean import PROCESSED_DIR as P

for k in (25, 35):
    new = pd.read_csv(P / f"backtest_val_ownrace_lap{k}.csv")
    old = pd.read_csv(P / f"backtest_val_ownrace_lap{k}_FIRSTRUN.csv")
    df = new.copy()
    df["team_pitted"] = df["team_pit"].notna()
    df["abs_gap"] = df["lap_gap"].abs()
    g = df.groupby("race").agg(cases=("driver", "size"), same_call=("same_call", "mean"),
                               team_pitted=("team_pitted", "mean"), median_gap=("abs_gap", "median"))
    g["const_baseline"] = g["team_pitted"].apply(lambda p: max(p, 1 - p))
    base = (g["const_baseline"] * g["cases"]).sum() / g["cases"].sum()
    same, gap = df["same_call"].mean(), df["abs_gap"].median()
    key = ["race", "driver"]
    same_as_first = new.sort_values(key).reset_index(drop=True).equals(old.sort_values(key).reset_index(drop=True))
    print(f"\n== Lap {k}: {len(df)} cases")
    print(g.round(2).to_string())
    print(f"pooled same call {same:.0%} (hindsight constant baseline {base:.0%}), median gap {gap}")
    print("MARKS:", "PASS" if same >= 0.70 and gap <= 5 else "FAIL", "| identical to first run:", same_as_first)
