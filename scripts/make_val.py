from pathlib import Path
s = Path("scripts/backtest.py").read_text(encoding="utf-8")
pairs = [
 ('START = int(sys.argv[1])', 'START = int(sys.argv[1])\nVARIANT = sys.argv[2]\nPITFILE = "pit_loss.json" if VARIANT == "pooled" else "pit_loss_ownrace.json"'),
 ('PROCESSED_DIR / "pit_loss.json"', 'PROCESSED_DIR / PITFILE'),
 ('if r.get("holdout")', 'if r.get("validation")'),
 ('backtest_lap{START}.csv', 'backtest_val_{VARIANT}_lap{START}.csv'),
]
for a, b in pairs:
    assert a in s, a
    s = s.replace(a, b)
Path("scripts/backtest_val.py").write_text(s, encoding="utf-8")
print("ok")
