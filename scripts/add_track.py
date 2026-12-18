from pathlib import Path
p = Path("scripts/pit_cost.py")
s = p.read_text(encoding="utf-8")
old = '"2024_imola": (30.2, 6.6),'
new = old + '\n    "2025_austin": (25.1, 5.9), "2023_hungary": (22.1, 4.9), "2025_brazil": (23.4, 5.6),\n    "2024_austin": (24.4, 5.8), "2025_canada": (18.2, 6.1),'
assert old in s
p.write_text(s.replace(old, new), encoding="utf-8")
print("ok")
