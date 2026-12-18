from pathlib import Path
s = Path("scripts/measure_track_seg.py").read_text(encoding="utf-8")
old = '"2023_japan": 9173, "2023_austria": 9118, "2024_imola": 9515'
new = '"2025_austin": 9888, "2023_hungary": 9133, "2025_brazil": 9869, "2024_austin": 9617, "2025_canada": 9963'
assert old in s
Path("scripts/measure_track_seg_val.py").write_text(s.replace(old, new), encoding="utf-8")
print("ok")
