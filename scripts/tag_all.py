import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pitwall.tag import tag_all

if __name__ == "__main__":
    print()
    print(tag_all().to_string())