"""Measure green-flag ON-TRACK time between pit entry and pit exit, per race.

Uses OpenF1 pit, laps and location data for the development races only.
"""
import json
import time
from datetime import datetime, timedelta, timezone
from statistics import median
from urllib.error import HTTPError
from urllib.request import urlopen

RACES = {
    "2024_bahrain": 9472, "2023_monza": 9157, "2023_abudhabi": 9197,
    "2024_spain": 9539, "2023_singapore": 9165, "2024_monaco": 9523,
    "2024_brazil": 9636, "2024_britain": 9558,
}
STOPS_PER_RACE = 5


def get(query):
    """One throttled API call (stays under 30 requests per minute)."""
    for attempt in range(3):
        time.sleep(2.1)
        try:
            with urlopen("https://api.openf1.org/v1/" + query, timeout=60) as r:
                return json.load(r)
        except HTTPError as e:
            if e.code == 404:          # no matching rows
                return []
            if e.code != 429 or attempt == 2:
                raise
            time.sleep(60)


def parse(s):
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def fmt(d):
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")


def location(key, drv, start, end):
    rows = get(f"location?session_key={key}&driver_number={drv}"
               f"&date>{fmt(start)}&date<{fmt(end)}")
    pts = [(parse(r["date"]), r["x"], r["y"]) for r in rows
           if r["x"] or r["y"]]        # (0, 0) means no signal
    return sorted(pts)


def stationary_time(pts):
    """Middle of the longest run where the car barely moves."""
    best, start = (0, 0), 0
    for i in range(1, len(pts)):
        moved = abs(pts[i][1] - pts[i-1][1]) + abs(pts[i][2] - pts[i-1][2])
        if moved > 5:
            start = i
        elif i - start > best[1] - best[0]:
            best = (start, i)
    return pts[(best[0] + best[1]) // 2][0] if best[1] else None


def nearest(pts, xy):
    return min(pts, key=lambda p: (p[1] - xy[0])**2 + (p[2] - xy[1])**2)


def measure_stop(key, stop, laps):
    drv, lane = stop["driver_number"], stop["lane_duration"]
    date = parse(stop["date"])
    around = location(key, drv, date - timedelta(seconds=60),
                      date + timedelta(seconds=60))
    still = stationary_time(around)
    if still is None:
        return None
    # Works whether the API's timestamp marks pit entry or pit exit
    entry = date if still > date else date - timedelta(seconds=lane)
    leave = entry + timedelta(seconds=lane)
    pit = location(key, drv, entry - timedelta(seconds=2),
                   leave + timedelta(seconds=2))
    if not pit:
        return None
    entry_xy = min(pit, key=lambda p: abs(p[0] - entry))[1:]
    exit_xy = min(pit, key=lambda p: abs(p[0] - leave))[1:]

    # Reference: this driver's most typical (median pace) lap
    mine = [l for l in laps if l["driver_number"] == drv and l["lap_duration"]
            and l["date_start"] and not l["is_pit_out_lap"]]
    if not mine:
        return None
    typical = median(l["lap_duration"] for l in mine)
    ref = min(mine, key=lambda l: abs(l["lap_duration"] - typical))
    begin = parse(ref["date_start"])
    pts = location(key, drv, begin, begin + timedelta(seconds=2 * typical))

    # Entry is late in the reference lap; exit is the first pass after it
    first = [p for p in pts if (p[0] - begin).total_seconds() <= typical + 5]
    if not first:
        return None
    t_in = nearest([p for p in first
                    if (p[0] - begin).total_seconds() > typical / 2] or first,
                   entry_xy)[0]
    after = [p for p in pts if 0 < (p[0] - t_in).total_seconds() < lane + 5]
    if not after:
        return None
    seg = (nearest(after, exit_xy)[0] - t_in).total_seconds()
    return seg, lane


def main():
    for race, key in RACES.items():
        stops = [s for s in get(f"pit?session_key={key}")
                 if s.get("lane_duration") and s.get("date")]
        if not stops:
            print(f"{race}: no usable pit data")
            continue
        usual = median(s["lane_duration"] for s in stops)
        normal = [s for s in stops if s["lane_duration"] < min(1.2 * usual, 60)]
        laps = get(f"laps?session_key={key}")
        results = []
        for stop in normal:
            out = measure_stop(key, stop, laps)
            if out:
                results.append(out)
            if len(results) == STOPS_PER_RACE:
                break
        if not results:
            print(f"{race}: nothing measured")
            continue
        segs = [r[0] for r in results]
        print(f"{race:16s} n={len(segs)}  track_seg={median(segs):5.1f}s  "
              f"range={min(segs):.1f}-{max(segs):.1f}  "
              f"lane={median(r[1] for r in results):.1f}s")


if __name__ == "__main__":
    main()