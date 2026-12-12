"""Download one OpenF1 session and save its raw tables as Parquet."""
import time
from pathlib import Path
import yaml
import pandas as pd
import requests

BASE = "https://api.openf1.org/v1"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

TABLES = ["drivers", "laps", "stints", "pit", "position", "weather", "race_control"]
DROP_COLS = {"laps": ["segments_sector_1", "segments_sector_2", "segments_sector_3"]}


def _get(endpoint: str, **params) -> pd.DataFrame:
    """One polite request to OpenF1 -> DataFrame."""
    for _ in range(3):
        time.sleep(2.5)  # stay under 30 requests/minute
        r = requests.get(f"{BASE}/{endpoint}", params=params, timeout=60)
        if r.status_code == 429:  # rate limited: wait, then retry
            time.sleep(15)
            continue
        r.raise_for_status()
        return pd.DataFrame(r.json())
    raise RuntimeError(f"Gave up on {endpoint} {params}")


def ingest_session(session_key: int, label: str, force: bool = False) -> Path:
    """Save all raw tables of one session to data/raw/<label>/ as Parquet."""
    out_dir = RAW_DIR / label
    done_marker = out_dir / "_DONE"

    if done_marker.exists() and not force:
        print(f"{label}: already downloaded, skipping")
        return out_dir

    out_dir.mkdir(parents=True, exist_ok=True)

    session = _get("sessions", session_key=session_key)
    session.to_parquet(out_dir / "session.parquet", index=False)

    for table in TABLES:
        df = _get(table, session_key=session_key)
        df = df.drop(columns=DROP_COLS.get(table, []), errors="ignore")
        df.to_parquet(out_dir / f"{table}.parquet", index=False)
        print(f"{label}: saved {table} {df.shape}")

    done_marker.touch()  # only written if everything above succeeded
    return out_dir

def list_race_sessions(year: int) -> pd.DataFrame:
    """All Grand Prix race sessions of a season (sprints excluded)."""
    df = _get("sessions", year=year, session_name="Race")
    cols = ["session_key", "year", "date_start", "country_name",
            "location", "circuit_short_name"]
    return df[cols].sort_values("date_start").reset_index(drop=True)

CONFIG_PATH = PROJECT_ROOT / "config" / "races.yaml"


def load_race_config() -> list[dict]:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["races"]


def ingest_all(force: bool = False) -> list[str]:
    """Download every race in races.yaml. Finished races are skipped."""
    failed = []
    for race in load_race_config():
        try:
            ingest_session(race["session_key"], race["label"], force=force)
        except Exception as e:  # keep going if one race fails
            print(f"FAILED {race['label']}: {e}")
            failed.append(race["label"])
    print("Failed races:", failed if failed else "none")
    return failed


def check_downloads() -> pd.DataFrame:
    """Confirm each folder is complete and matches the intended race."""
    rows = []
    for race in load_race_config():
        d = RAW_DIR / race["label"]
        if not (d / "_DONE").exists():
            rows.append({"label": race["label"], "status": "MISSING"})
            continue
        s = pd.read_parquet(d / "session.parquet").iloc[0]
        laps = pd.read_parquet(d / "laps.parquet")
        rows.append({
            "label": race["label"],
            "status": "ok",
            "year_ok": int(s["year"]) == race["year"],
            "country": s["country_name"],
            "circuit": s["circuit_short_name"],
            "lap_rows": len(laps),
            "max_lap": int(laps["lap_number"].max()),
        })
    return pd.DataFrame(rows)