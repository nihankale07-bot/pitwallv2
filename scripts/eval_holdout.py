import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from pitwall.evaluate import evaluate_holdout

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    res = evaluate_holdout()
    print(res.to_string(index=False))
    print("\nMEAN error per race")
    print(res.groupby("race")[["naive", "r30"]].mean().round(3))

    n = len(res)
    need = int(np.ceil(2 * n / 3))
    beats = int((res["r30"] < res["naive"]).sum())
    print("\nMEDIAN naive:", round(res["naive"].median(), 3),
          "| MEDIAN r30:", round(res["r30"].median(), 3))
    print("WORST r30 case:", round(res["r30"].max(), 2))
    print("r30 beats naive in", beats, "of", n)

    print("\nPRE-REGISTERED CHECKS")
    checks = {
        "median r30 < median naive": res["r30"].median() < res["naive"].median(),
        f"r30 beats naive in at least {need} of {n}": beats >= need,
        "worst r30 case under 1.5 s": res["r30"].max() < 1.5,
    }
    for name, ok in checks.items():
        print(("PASS  " if ok else "FAIL  ") + name)