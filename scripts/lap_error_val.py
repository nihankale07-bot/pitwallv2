import pandas as pd
from pitwall.evaluate import _load, _split, _prior_from, _score_race
from pitwall.ingest import load_race_config
from pitwall.pace import fit_race

df = _load()
dev, _ = _split()
val = [r["label"] for r in load_race_config() if r.get("validation")]
fits = {r: fit_race(df[df["race"] == r]) for r in dev}
slope, wear = _prior_from(fits)
rows = []
for race in val:
    rows += _score_race(df[df["race"] == race], race, slope, wear)
t = pd.DataFrame(rows)
for c in ("naive", "r30"):
    t[c + "_w"] = t[c] * t["n"]
g = t.groupby("race")[["n", "naive_w", "r30_w"]].sum()
print(pd.DataFrame({"naive": g["naive_w"] / g["n"], "v1": g["r30_w"] / g["n"]}).round(3))
naive, v1 = t["naive_w"].sum() / t["n"].sum(), t["r30_w"].sum() / t["n"].sum()
print(f"\npooled naive={naive:.3f} v1={v1:.3f}  MARK:", "PASS" if v1 < naive else "FAIL")
