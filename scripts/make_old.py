from pathlib import Path
s = Path("scripts/backtest.py").read_text(encoding="utf-8")
pairs = [
 ('if r.get("holdout")', 'if r.get("holdout") and not r.get("validation")'),
 ('backtest_lap{START}.csv', 'backtest_oldholdout_lap{START}.csv'),
 ("except (SystemExit, KeyError) as e:", "except (SystemExit, KeyError, ValueError) as e:"),
]
for a, b in pairs:
    assert s.count(a) == 1, a
    s = s.replace(a, b)
Path("scripts/backtest_old.py").write_text(s, encoding="utf-8")

Path("scripts/report_old.py").write_text('''import pandas as pd
from pitwall.clean import PROCESSED_DIR as P
for k in (25, 35):
    df = pd.read_csv(P / f"backtest_oldholdout_lap{k}.csv")
    gap = df["lap_gap"].abs()
    print(f"Lap {k}: {len(df)} cases", df.groupby("race").size().to_dict(),
          f"| same call {df['same_call'].mean():.0%}, median gap {gap.median()}")
    old = P / f"backtest_lap{k}.csv"
    if old.exists():
        o = pd.read_csv(old)
        o = o[o["race"].isin(df["race"].unique())]
        print("   earlier file:", len(o), "cases", o.groupby("race").size().to_dict())
''', encoding="utf-8")
print("ok")
