import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from pitwall.ingest import ingest_all, check_downloads
from pitwall.clean import clean_all
from pitwall.tag import tag_all
from pitwall.filters import build_clean_all

if __name__ == "__main__":
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)

    print("== 1/4 ingest")
    failed = ingest_all()
    if failed:
        raise SystemExit(f"Re-run to retry: {failed}")
    print(check_downloads().to_string())

    print("\n== 2/4 clean")
    print(clean_all().to_string())

    print("\n== 3/4 tag")
    print(tag_all().to_string())

    print("\n== 4/4 filter")
    print(build_clean_all().to_string())