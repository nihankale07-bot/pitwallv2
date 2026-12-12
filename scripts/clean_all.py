import sys
from pathlib import Path

# make sure OUR src folder is searched first
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pitwall.clean import clean_all

if __name__ == "__main__":
    qc = clean_all()
    print()
    print(qc.to_string())