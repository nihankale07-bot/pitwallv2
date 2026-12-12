import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pitwall.neutral import fetch_study, build_events, summarise

if __name__ == "__main__":
    fetch_study()
    races, events = build_events()
    summarise(races, events)