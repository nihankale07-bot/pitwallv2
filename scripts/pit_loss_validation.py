import json

from pitwall.clean import PROCESSED_DIR as P
from pitwall.ingest import load_race_config
from pitwall.pit_loss import finalize_pit_loss, measure_all

new = [r["label"] for r in load_race_config() if r.get("validation")]
bak = json.loads((P / "pit_loss.json.v1bak").read_text())

measure_all()
table, out, _ = finalize_pit_loss()            # overwrites pit_loss.json; backup is safe
print(table[table["race"].isin(new)].to_string(index=False))

pooled = bak["pooled_median"]
own = {r: out["per_race"][r] for r in new}

primary = {**bak, "per_race": {**bak["per_race"], **{r: pooled for r in new}}}
secondary = {**bak, "per_race": {**bak["per_race"], **own}}
(P / "pit_loss.json").write_text(json.dumps(primary, indent=2))
(P / "pit_loss_ownrace.json").write_text(json.dumps(secondary, indent=2))
print("\npooled (primary) =", pooled)
print("own-race (secondary) =", own)