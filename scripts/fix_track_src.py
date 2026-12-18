from pathlib import Path
p = Path("src/pitwall/ghost.py")
s = p.read_text(encoding="utf-8")
old = '"2024_britain": (28.4, 12.6),'
new = old + '\n    "2023_japan": (23.5, 5.4), "2023_austria": (21.9, 4.4), "2024_imola": (30.2, 6.6),\n    "2025_austin": (25.1, 5.9), "2023_hungary": (22.1, 4.9), "2025_brazil": (23.4, 5.6),\n    "2024_austin": (24.4, 5.8), "2025_canada": (18.2, 6.1),'
assert s.count(old) == 1
p.write_text(s.replace(old, new), encoding="utf-8")
print("ok")
