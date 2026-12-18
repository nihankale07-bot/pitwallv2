from pathlib import Path
p = Path("scripts/backtest_val.py")
s = p.read_text(encoding="utf-8")
old = "except (SystemExit, KeyError) as e:"
assert s.count(old) == 1
p.write_text(s.replace(old, "except (SystemExit, KeyError, ValueError) as e:"), encoding="utf-8")
print("ok")
