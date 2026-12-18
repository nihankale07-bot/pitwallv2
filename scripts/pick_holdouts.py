import json, random, time, urllib.request, urllib.error

BASE = "https://api.openf1.org/v1/"
USED_KEYS = {9472, 9157, 9197, 9539, 9165, 9523, 9636, 9558}
USED_EVENTS = {(2023, "Suzuka"), (2023, "Spielberg"), (2024, "Imola")}
SEED, WANTED = 20261217, 5

def get(path):
    for attempt in range(5):
        time.sleep(2.5)  # stay under the rate limit
        try:
            with urllib.request.urlopen(BASE + path, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            if e.code != 429:
                raise
            time.sleep(30)
    raise RuntimeError("rate limited: " + path)

pool = []
for year in (2023, 2024, 2025):
    for s in get(f"sessions?year={year}&session_name=Race"):
        event = (year, s["circuit_short_name"])
        if s["session_key"] not in USED_KEYS and event not in USED_EVENTS:
            pool.append(s)

pool.sort(key=lambda s: s["session_key"])
random.Random(SEED).shuffle(pool)

picked = 0
for s in pool:
    key = s["session_key"]
    stints = get(f"stints?session_key={key}")
    control = get(f"race_control?session_key={key}")
    name = f'{s["year"]} {s["circuit_short_name"]} ({key})'
    if not stints or not control:
        print("skip, no data:", name)
    elif any(x.get("compound") in ("INTERMEDIATE", "WET") for x in stints):
        print("skip, wet:", name)
    elif any(x.get("flag") == "RED" for x in control):
        print("skip, red flag:", name)
    else:
        print("PICK:", name)
        picked += 1
        if picked == WANTED:
            break