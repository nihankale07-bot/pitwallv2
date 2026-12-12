import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pitwall.filters import build_clean_all

if __name__ == "__main__":
    print(build_clean_all().to_string())