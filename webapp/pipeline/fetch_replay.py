"""Resumable OpenF1 location & drivers fetcher, coverage checker, and compact replay builder.

Usage:
  python webapp/pipeline/fetch_replay.py fetch 2025_austin
  python webapp/pipeline/fetch_replay.py coverage 2025_austin
  python webapp/pipeline/fetch_replay.py build 2025_austin
"""
import gzip
import json
import sys
import time
from datetime import timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pitwall.clean import PROCESSED_DIR  # noqa: E402
from pitwall.ingest import RAW_DIR, load_race_config  # noqa: E402
from pitwall.replay import RaceData, track_status  # noqa: E402

OPENF1_BASE = "https://api.openf1.org/v1/"
WINDOW_MINUTES = 10
SAMPLE_HZ = 2
SAMPLE_STEP_MS = 1000 // SAMPLE_HZ  # 500 ms
GAP_FLAG_MS = 2500  # gaps > 2.5s flagged as interpolated


def _session_key(race: str) -> int:
    for r in load_race_config():
        if r["label"] == race:
            return int(r["session_key"])
    raise KeyError(f"Unknown race: {race}")


def _api_get(query: str) -> list:
    """One throttled OpenF1 call (~2.1s), retrying 429s, 404->[], failing fast on other errors."""
    for attempt in range(3):
        time.sleep(2.1)
        try:
            with urlopen(OPENF1_BASE + query, timeout=60) as resp:
                return json.load(resp)
        except HTTPError as e:
            if e.code == 404:
                return []
            if e.code == 429 and attempt < 2:
                print(f"  429 rate limited on {query}; sleeping 60s...", flush=True)
                time.sleep(60)
                continue
            raise RuntimeError(f"HTTP {e.code} on {query}: {e.reason}") from e
        except URLError as e:
            if attempt < 2:
                print(f"  Network error on {query}: {e.reason}; retrying in 10s...", flush=True)
                time.sleep(10)
                continue
            raise RuntimeError(f"Network error on {query}: {e.reason}") from e
    raise RuntimeError(f"Repeated 429 rate limits on {query}")


def _fmt_iso(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%S.%f")


def _race_window(data: RaceData) -> tuple[pd.Timestamp, pd.Timestamp]:
    t0 = data.laps["date_start"].dropna().min()
    t_end = data.laps["lap_end_time"].dropna().max()
    return t0, t_end


def _cache_dir(race: str) -> Path:
    d = RAW_DIR / race / "location_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_race(race: str) -> None:
    key = _session_key(race)
    data = RaceData.load(race)
    t0, t_end = _race_window(data)
    start = t0 - pd.Timedelta(seconds=15)
    end = t_end + pd.Timedelta(seconds=120)

    cdir = _cache_dir(race)
    drv_path = cdir / "drivers.json"
    if drv_path.exists():
        drivers = json.loads(drv_path.read_text(encoding="utf-8"))
    else:
        drivers = _api_get(f"drivers?session_key={key}")
        drv_path.write_text(json.dumps(drivers), encoding="utf-8")
        print(f"[{race}] fetched {len(drivers)} drivers", flush=True)

    drv_nums = sorted({int(d["driver_number"]) for d in drivers})
    windows = []
    cur = start
    while cur < end:
        nxt = min(cur + pd.Timedelta(minutes=WINDOW_MINUTES), end)
        windows.append((cur, nxt))
        cur = nxt

    total = len(drv_nums) * len(windows)
    done = 0
    fetched = 0
    for drv in drv_nums:
        for wi, (w0, w1) in enumerate(windows):
            done += 1
            out_path = cdir / f"loc_{drv}_{wi:02d}.json"
            if out_path.exists():
                continue
            rows = _api_get(
                f"location?session_key={key}&driver_number={drv}"
                f"&date>{_fmt_iso(w0)}&date<{_fmt_iso(w1)}"
            )
            out_path.write_text(json.dumps(rows), encoding="utf-8")
            fetched += 1
            print(
                f"[{race}] {done}/{total} (drv {drv} w{wi:02d}) -> {len(rows)} rows",
                flush=True,
            )
    print(f"[{race}] fetch complete. {fetched} new API calls, {total} windows cached.", flush=True)


def _load_driver_raw_location(cdir: Path, drv: int) -> tuple[list[tuple[int, int, int]], int]:
    """Return ([(t_ms_utc_ns_or_ts, x, y)], zero_zero_count) sorted by timestamp."""
    files = sorted(cdir.glob(f"loc_{drv}_*.json"))
    pts = []
    zeros = 0
    for fp in files:
        rows = json.loads(fp.read_text(encoding="utf-8"))
        for r in rows:
            x, y = r.get("x", 0), r.get("y", 0)
            if not x and not y:
                zeros += 1
                continue
            ts = pd.Timestamp(r["date"])
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            pts.append((ts.value, int(round(x)), int(round(y))))
    pts.sort(key=lambda p: p[0])
    # deduplicate identical timestamps
    dedup = []
    last_t = None
    for t, x, y in pts:
        if t != last_t:
            dedup.append((t, x, y))
            last_t = t
    return dedup, zeros


def coverage_report(race: str) -> None:
    cdir = _cache_dir(race)
    drivers = json.loads((cdir / "drivers.json").read_text(encoding="utf-8"))
    data = RaceData.load(race)
    t0, t_end = _race_window(data)
    t0_ns, tend_ns = t0.value, t_end.value
    race_secs = (tend_ns - t0_ns) / 1e9

    print(f"=== Coverage report for {race} (race duration {race_secs:.1f}s) ===")
    print(f"{'DRV':>4} {'ACR':>4} {'SAMPLES':>8} {'SHARE':>7} {'MAX_GAP_S':>10} {'ZERO_ZERO':>10}")
    for d in sorted(drivers, key=lambda r: int(r["driver_number"])):
        drv = int(d["driver_number"])
        acr = d.get("name_acronym", "?")
        pts, zeros = _load_driver_raw_location(cdir, drv)
        in_race = [p for p in pts if t0_ns <= p[0] <= tend_ns]
        if len(in_race) < 2:
            print(f"{drv:>4} {acr:>4} {len(in_race):>8} {0.0:>6.1%} {race_secs:>10.1f} {zeros:>10}")
            continue
        ts = np.array([p[0] for p in in_race], dtype=np.int64)
        gaps_s = np.diff(ts) / 1e9
        max_gap = float(gaps_s.max())
        # Active span covered (excluding gaps > 5s)
        covered_s = float(gaps_s[gaps_s <= 5.0].sum())
        share = min(1.0, covered_s / race_secs) if race_secs > 0 else 0.0
        print(f"{drv:>4} {acr:>4} {len(in_race):>8} {share:>6.1%} {max_gap:>10.1f} {zeros:>10}")


def _resample_trajectory(
    pts: list[tuple[int, int, int]], t0_ns: int, max_t_ms: int
) -> tuple[list[list[int]], list[list[int]]]:
    """Resample (t_ns, x, y) onto uniform 500ms grid [0, max_t_ms].

    Returns (samples [[t_ms, x, y], ...], gap_intervals [[start_ms, end_ms], ...]).
    """
    if not pts:
        return [], [[0, max_t_ms]]

    t_ms_raw = (np.array([p[0] for p in pts], dtype=np.int64) - t0_ns) / 1e6
    x_raw = np.array([p[1] for p in pts], dtype=float)
    y_raw = np.array([p[2] for p in pts], dtype=float)

    # Identify gaps > GAP_FLAG_MS
    gaps = []
    if t_ms_raw[0] > GAP_FLAG_MS:
        gaps.append([0, int(round(t_ms_raw[0]))])
    diffs = np.diff(t_ms_raw)
    for idx in np.where(diffs > GAP_FLAG_MS)[0]:
        gaps.append([int(round(t_ms_raw[idx])), int(round(t_ms_raw[idx + 1]))])
    if max_t_ms - t_ms_raw[-1] > GAP_FLAG_MS:
        gaps.append([int(round(t_ms_raw[-1])), max_t_ms])

    grid = np.arange(0, max_t_ms + 1, SAMPLE_STEP_MS, dtype=np.int64)
    xi = np.rint(np.interp(grid, t_ms_raw, x_raw)).astype(int)
    yi = np.rint(np.interp(grid, t_ms_raw, y_raw)).astype(int)
    samples = [[int(t), int(x), int(y)] for t, x, y in zip(grid, xi, yi)]
    return samples, gaps


def _build_track_and_pit(
    data: RaceData, raw_by_drv: dict[int, list[tuple[int, int, int]]], t0_ns: int
) -> dict:
    # Pick a clean fast non-pit lap near the middle/early race for track polyline
    clean = data.laps[
        (~data.laps["is_pit_out_lap"])
        & data.laps["lap_duration"].notna()
        & data.laps["date_start"].notna()
        & data.laps["lap_end_time"].notna()
    ].copy()
    med = clean["lap_duration"].median()
    clean["diff"] = (clean["lap_duration"] - med).abs()
    track_pts = []
    start_finish = [0, 0]
    for row in clean.sort_values("diff").itertuples():
        pts = raw_by_drv.get(int(row.driver_number), [])
        s_ns, e_ns = row.date_start.value, row.lap_end_time.value
        seg = [(x, y) for t, x, y in pts if s_ns <= t <= e_ns]
        if len(seg) >= 80:
            # Interpolate exact start/finish position at lap start timestamp
            t_arr = np.array([t for t, _, _ in pts], dtype=np.int64)
            x_arr = np.array([x for _, x, _ in pts], dtype=float)
            y_arr = np.array([y for _, _, y in pts], dtype=float)
            sf_x = int(round(float(np.interp(s_ns, t_arr, x_arr))))
            sf_y = int(round(float(np.interp(s_ns, t_arr, y_arr))))
            # Downsample slightly for clean track outline (~250-350 pts)
            step = max(1, len(seg) // 300)
            track_pts = [[x, y] for x, y in seg[::step]]
            start_finish = [sf_x, sf_y]
            break

    if not track_pts:
        raise RuntimeError(f"Could not extract track polyline for {data.race}")

    # Pit-lane polyline from real pit stops (last 6s of in-lap through first 12s of out-lap)
    pit_pts = []
    laps_sorted = data.laps.sort_values(["driver_number", "lap_number"])
    for drv, mine in laps_sorted.groupby("driver_number"):
        pts = raw_by_drv.get(int(drv), [])
        if not pts:
            continue
        out_laps = mine[mine["is_pit_out_lap"] & mine["date_start"].notna()]
        for row in out_laps.itertuples():
            t_cross = row.date_start.value
            w0 = t_cross - int(8 * 1e9)
            w1 = t_cross + int(18 * 1e9)
            seg = [[x, y] for t, x, y in pts if w0 <= t <= w1]
            if len(seg) >= 20:
                pit_pts = seg[:: max(1, len(seg) // 80)]
                break
        if pit_pts:
            break

    xs = [p[0] for p in track_pts]
    ys = [p[1] for p in track_pts]
    return {
        "polyline": track_pts,
        "pit_lane": pit_pts,
        "start_finish": start_finish,
        "bounds": {
            "min_x": min(xs),
            "max_x": max(xs),
            "min_y": min(ys),
            "max_y": max(ys),
        },
    }


def _extract_events(data: RaceData, t0_ns: int, max_t_ms: int) -> list[dict]:
    events = []
    cur_status = "GREEN"
    cur_start = 0
    for row in data.rc.itertuples():
        t_ms = int(round((row.t.value - t0_ns) / 1e6))
        if t_ms < 0:
            t_ms = 0
        new_status = track_status(data.rc, row.t)
        if new_status != cur_status:
            if cur_status in ("SC", "VSC", "RED") and t_ms > cur_start:
                events.append({"type": cur_status, "start_ms": cur_start, "end_ms": t_ms})
            cur_status = new_status
            cur_start = t_ms
    if cur_status in ("SC", "VSC", "RED") and max_t_ms > cur_start:
        events.append({"type": cur_status, "start_ms": cur_start, "end_ms": max_t_ms})
    return events


def build_replay_file(race: str, plot_png: bool = True) -> Path:
    cdir = _cache_dir(race)
    api_drivers = json.loads((cdir / "drivers.json").read_text(encoding="utf-8"))
    data = RaceData.load(race)
    t0, t_end = _race_window(data)
    t0_ns = t0.value
    max_t_ms = int(round((t_end.value - t0_ns) / 1e6))

    raw_by_drv = {}
    zeros_by_drv = {}
    for d in api_drivers:
        drv = int(d["driver_number"])
        pts, zeros = _load_driver_raw_location(cdir, drv)
        raw_by_drv[drv] = pts
        zeros_by_drv[drv] = zeros

    track = _build_track_and_pit(data, raw_by_drv, t0_ns)
    events = _extract_events(data, t0_ns, max_t_ms)

    # Real finishing order & times
    last_laps = (
        data.laps.dropna(subset=["lap_end_time"])
        .sort_values(["lap_number", "lap_end_time"])
        .groupby("driver_number")
        .tail(1)
        .sort_values(["lap_number", "lap_end_time"], ascending=[False, True])
    )
    winner_t = last_laps.iloc[0]["lap_end_time"]
    winner_laps = int(last_laps.iloc[0]["lap_number"])
    result = []
    for pos, row in enumerate(last_laps.itertuples(), start=1):
        t_ms = int(round((row.lap_end_time.value - t0_ns) / 1e6))
        gap_s = (row.lap_end_time - winner_t).total_seconds() if row.lap_number == winner_laps else None
        result.append(
            {
                "position": pos,
                "driver_number": int(row.driver_number),
                "name_acronym": row.name_acronym,
                "laps_completed": int(row.lap_number),
                "finish_ms": t_ms,
                "gap_s": round(gap_s, 3) if gap_s is not None else None,
            }
        )

    # Drivers + trajectories + laps
    drivers_out = []
    laps_out = {}
    for d in sorted(api_drivers, key=lambda r: int(r["driver_number"])):
        drv = int(d["driver_number"])
        mine = data.laps[data.laps["driver_number"] == drv].sort_values("lap_number")
        if mine.empty:
            continue
        drv_end_ts = mine["lap_end_time"].dropna().max()
        drv_max_ms = int(round((drv_end_ts.value - t0_ns) / 1e6)) if pd.notna(drv_end_ts) else max_t_ms
        samples, gaps = _resample_trajectory(raw_by_drv[drv], t0_ns, min(max_t_ms, drv_max_ms))
        colour = d.get("team_colour") or "CCCCCC"
        if not colour.startswith("#"):
            colour = "#" + colour
        drivers_out.append(
            {
                "driver_number": drv,
                "name_acronym": d.get("name_acronym") or str(mine["name_acronym"].iloc[0]),
                "full_name": d.get("full_name") or str(mine["name_acronym"].iloc[0]),
                "team_name": str(mine["team_name"].iloc[0]),
                "team_colour": colour,
                "zero_zero_rows": zeros_by_drv[drv],
                "last_valid_sample_ms": samples[-1][0] if samples else 0,
                "interpolated_gaps_ms": gaps,
                "samples": samples,
            }
        )
        drv_laps = []
        for row in mine.itertuples():
            s_ms = int(round((row.date_start.value - t0_ns) / 1e6)) if pd.notna(row.date_start) else None
            e_ms = int(round((row.lap_end_time.value - t0_ns) / 1e6)) if pd.notna(row.lap_end_time) else None
            drv_laps.append(
                {
                    "lap": int(row.lap_number),
                    "start_ms": s_ms,
                    "end_ms": e_ms,
                    "duration_s": round(float(row.lap_duration), 3) if pd.notna(row.lap_duration) else None,
                    "compound": row.compound if pd.notna(row.compound) else None,
                    "tyre_age": int(row.tyre_age) if pd.notna(row.tyre_age) else None,
                    "stint": int(row.stint_number) if pd.notna(row.stint_number) else None,
                    "is_pit_out": bool(row.is_pit_out_lap),
                }
            )
        laps_out[str(drv)] = drv_laps

    payload = {
        "race": race,
        "session_key": _session_key(race),
        "t0_iso": t0.tz_convert("UTC").isoformat(),
        "duration_ms": max_t_ms,
        "sample_hz": SAMPLE_HZ,
        "total_laps": winner_laps,
        "track": track,
        "events": events,
        "result": result,
        "drivers": drivers_out,
        "laps": laps_out,
    }

    out_dir = PROCESSED_DIR / "replay"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{race}.json.gz"
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[{race}] wrote {out_path} ({size_mb:.2f} MB)", flush=True)

    if plot_png:
        png_path = out_dir / f"{race}_validation.png"
        fig, ax = plt.subplots(figsize=(9, 7), facecolor="#0d1117")
        ax.set_facecolor("#0d1117")
        tx = [p[0] for p in track["polyline"]] + [track["polyline"][0][0]]
        ty = [p[1] for p in track["polyline"]] + [track["polyline"][0][1]]
        ax.plot(tx, ty, color="#4b5563", linewidth=3, label="Track")
        if track["pit_lane"]:
            px = [p[0] for p in track["pit_lane"]]
            py = [p[1] for p in track["pit_lane"]]
            ax.plot(px, py, color="#f59e0b", linewidth=2, linestyle="--", label="Pit lane")
        for drv_obj in drivers_out[:5]:
            sx = [s[1] for s in drv_obj["samples"][::10]]
            sy = [s[2] for s in drv_obj["samples"][::10]]
            ax.plot(sx, sy, color=drv_obj["team_colour"], alpha=0.35, linewidth=0.8)
        sf = track["start_finish"]
        ax.scatter([sf[0]], [sf[1]], color="#ffffff", s=60, zorder=5, label="Start/Finish")
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(f"{race} — Track, Pit Lane & Sample Trajectories ({size_mb:.2f} MB)", color="white")
        ax.legend(loc="upper right", facecolor="#161b22", labelcolor="white")
        fig.savefig(png_path, dpi=140, bbox_inches="tight")
        plt.close(fig)
        print(f"[{race}] wrote {png_path}", flush=True)

    return out_path


def evaluate_gates(race: str) -> dict:
    """Run all 4 pre-set quality gates on data/processed/replay/<race>.json.gz."""
    out_dir = PROCESSED_DIR / "replay"
    gz_path = out_dir / f"{race}.json.gz"
    if not gz_path.exists():
        return {"race": race, "passed": False, "reason": "missing replay file"}

    size_mb = gz_path.stat().st_size / (1024 * 1024)
    size_ok = size_mb <= 6.0

    with gzip.open(gz_path, "rt", encoding="utf-8") as f:
        rep = json.load(f)

    cdir = _cache_dir(race)
    data = RaceData.load(race)
    t0, t_end = _race_window(data)
    t0_ns, tend_ns = t0.value, t_end.value

    # 1. Coverage gate: max gap <= 5.0s for finishers
    winner_laps = rep["total_laps"]
    finishers = {r["driver_number"] for r in rep["result"] if r["laps_completed"] >= winner_laps - 1}
    finisher_max_gap = 0.0
    total_zeros = 0
    for d in rep["drivers"]:
        drv = int(d["driver_number"])
        pts, zeros = _load_driver_raw_location(cdir, drv)
        total_zeros += zeros
        if drv not in finishers:
            continue
        in_race = [p for p in pts if t0_ns <= p[0] <= tend_ns]
        if len(in_race) < 2:
            finisher_max_gap = max(finisher_max_gap, (tend_ns - t0_ns) / 1e9)
        else:
            gaps_s = np.diff(np.array([p[0] for p in in_race], dtype=np.int64)) / 1e9
            finisher_max_gap = max(finisher_max_gap, float(gaps_s.max()))
    coverage_ok = finisher_max_gap <= 5.0

    # 2. Clock alignment gate v2: normal laps median <= 60 and p95 <= 250 (no shifts)
    sf = rep["track"]["start_finish"]
    drv_by_num = {int(d["driver_number"]): d for d in rep["drivers"]}
    norm_dists = []
    for drv_num, d in drv_by_num.items():
        samples = np.array(d["samples"], dtype=float)
        if len(samples) == 0:
            continue
        t_arr, x_arr, y_arr = samples[:, 0], samples[:, 1], samples[:, 2]
        laps = sorted(rep["laps"].get(str(drv_num), []), key=lambda l: l["lap"])
        for i, l in enumerate(laps):
            if l["lap"] < 2 or l["start_ms"] is None:
                continue
            nxt = laps[i + 1] if i + 1 < len(laps) else None
            is_out = bool(l["is_pit_out"])
            is_in = bool(
                nxt
                and (
                    nxt["is_pit_out"]
                    or (
                        l["stint"] is not None
                        and nxt["stint"] is not None
                        and nxt["stint"] != l["stint"]
                    )
                )
            )
            if is_out or is_in:
                continue
            px = float(np.interp(l["start_ms"], t_arr, x_arr))
            py = float(np.interp(l["start_ms"], t_arr, y_arr))
            norm_dists.append(float(np.hypot(px - sf[0], py - sf[1])))

    norm_med = float(np.median(norm_dists)) if norm_dists else 9999.0
    norm_p95 = float(np.percentile(norm_dists, 95)) if norm_dists else 9999.0
    clock_ok = (norm_med <= 60.0) and (norm_p95 <= 250.0)

    # 3. Result gate (Check B): finish time matches laps_clean for every driver
    clean_laps = pd.read_parquet(PROCESSED_DIR / race / "laps_clean.parquet")
    t0_ts = pd.Timestamp(rep["t0_iso"])
    clean_last = (
        clean_laps.dropna(subset=["lap_end_time"])
        .sort_values(["lap_number", "lap_end_time"])
        .groupby("driver_number")
        .tail(1)
        .set_index("driver_number")
    )
    result_mismatches = 0
    for r in rep["result"]:
        row = clean_last.loc[r["driver_number"]]
        clean_ms = int(round((row["lap_end_time"].tz_convert("UTC") - t0_ts).total_seconds() * 1000))
        if abs(r["finish_ms"] - clean_ms) > 1 or r["laps_completed"] != int(row["lap_number"]):
            result_mismatches += 1
    result_ok = result_mismatches == 0

    passed = bool(coverage_ok and clock_ok and result_ok and size_ok)
    gate_res = {
        "race": race,
        "passed": passed,
        "gate_version": "v2",
        "finisher_max_gap_s": round(finisher_max_gap, 2),
        "zero_zero_rows": total_zeros,
        "coverage_ok": coverage_ok,
        "normal_median_dist": round(norm_med, 1),
        "normal_p95_dist": round(norm_p95, 1),
        "clock_ok": clock_ok,
        "result_mismatches": result_mismatches,
        "result_ok": result_ok,
        "size_mb": round(size_mb, 2),
        "size_ok": size_ok,
    }
    (out_dir / f"{race}_gate.json").write_text(json.dumps(gate_res, indent=2), encoding="utf-8")
    return gate_res


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    cmd, race_arg = sys.argv[1], sys.argv[2]
    if cmd == "fetch":
        fetch_race(race_arg)
    elif cmd == "coverage":
        coverage_report(race_arg)
    elif cmd == "build":
        build_replay_file(race_arg, plot_png=True)
        g = evaluate_gates(race_arg)
        print(f"[{race_arg}] gate={g}", flush=True)
    elif cmd == "gate":
        g = evaluate_gates(race_arg)
        print(json.dumps(g, indent=2))
    elif cmd == "build-all":
        races = sys.argv[2:]
        for r in races:
            print(f"\n>>> Starting {r}", flush=True)
            fetch_race(r)
            build_replay_file(r, plot_png=False)
            g = evaluate_gates(r)
            print(f"[{r}] gate={g}", flush=True)
    else:
        raise SystemExit(f"Unknown command: {cmd}")
