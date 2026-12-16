"""How much slower is a lap under SC / VSC than under green (k)?"""
from datetime import timedelta
from statistics import median

from measure_track_seg import RACES, get, parse


def windows(messages, deployed, ending):
    """(start, end) time pairs from race control messages."""
    out, start = [], None
    for m in sorted(messages, key=lambda m: m["date"]):
        text = (m.get("message") or "").upper()
        if text.startswith(deployed):
            start = parse(m["date"])
        elif start and (text.startswith(ending) or "RED FLAG" in text):
            out.append((start, parse(m["date"])))
            start = None
    return out


def split_laps(laps, sc, vsc):
    times = {"GREEN": [], "SC": [], "VSC": []}
    for lap in laps:
        dur = lap.get("lap_duration")
        if (not dur or not lap.get("date_start") or lap["is_pit_out_lap"]
                or lap["lap_number"] == 1):
            continue
        a = parse(lap["date_start"])
        b = a + timedelta(seconds=dur)
        if any(s <= a and b <= e for s, e in sc):
            times["SC"].append(dur)
        elif any(s <= a and b <= e for s, e in vsc):
            times["VSC"].append(dur)
        elif not any(a < e and b > s for s, e in sc + vsc):
            times["GREEN"].append(dur)
    return times


def main():
    for race, key in RACES.items():
        rc = get(f"race_control?session_key={key}")
        sc = windows(rc, "SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP")
        vsc = windows(rc, "VIRTUAL SAFETY CAR DEPLOYED",
                      "VIRTUAL SAFETY CAR ENDING")
        t = split_laps(get(f"laps?session_key={key}"), sc, vsc)
        if not t["GREEN"]:
            print(f"{race}: no green laps")
            continue
        green = median(t["GREEN"])
        line = f"{race:16s} green={green:6.1f}s"
        for name in ("SC", "VSC"):
            if t[name]:
                k = median(t[name]) / green
                line += f"  {name}: k={k:.2f} (n={len(t[name])})"
        print(line)

        if race == "2023_singapore" and t["SC"]:
            k = median(t["SC"]) / green
            print(f"  Singapore SC loss, model A: {29.9 - (k - 1) * 6.1:.1f}s")
            print(f"  Singapore SC loss, model B: {29.9 - k * 6.1:.1f}s")
            print("  Observed: 20.2s")


if __name__ == "__main__":
    main()