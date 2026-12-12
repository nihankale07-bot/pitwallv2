import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.pitloss import measure_all, finalize_pit_loss

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    stops, summary = measure_all()
    print("RAW (before cleaning)")
    print(summary.to_string())

    table, out, dropped = finalize_pit_loss()
    print("\nFINAL TABLE")
    print(table.to_string(index=False))
    print("\npooled median :", out["pooled_median"], "s")
    print("stop-to-stop sigma:", out["sigma"], "s")
    print("stops used / dropped:", out["n_stops_used"], "/", out["n_stops_dropped"])
    print("\nDropped stops:")
    print(dropped.to_string(index=False))