import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.traffic import estimate_traffic, BUCKETS

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    res = estimate_traffic()
    cols = [b[0] for b in BUCKETS]

    print("rank_ok:", res["rank_ok"].to_dict(), "\n")
    print("EXTRA SECONDS PER LAP vs free air (positive = slower)")
    print(res[[f"coef_{c}" for c in cols]].to_string())
    print("\nSTANDARD ERRORS")
    print(res[[f"se_{c}" for c in cols]].to_string())
    print("\nLAPS IN EACH BUCKET")
    print(res[[f"n_{c}" for c in cols]].to_string())

    coefs = res[[f"coef_{c}" for c in cols]]
    print("\nMEDIAN across races:")
    print(coefs.median().round(3).to_string())
    print("\nRaces with a positive coefficient (of", len(res), "):")
    print((coefs > 0).sum().to_string())