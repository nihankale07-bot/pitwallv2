import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.evaluate import evaluate_dev

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    res = evaluate_dev()
    print(res.groupby("race")[["naive", "r30"]].mean().round(3))
    print("\nMEDIAN overall   :", res[["naive", "r30"]].median().round(3).to_dict())
    print("WORST single case:", res[["naive", "r30"]].max().round(2).to_dict())
    print("r30 beats naive in", int((res["r30"] < res["naive"]).sum()), "of", len(res))