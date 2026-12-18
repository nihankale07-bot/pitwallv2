"""Shared ghost-field simulator and pit-window evaluation."""
import json

import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.pace_model import PaceModel
from pitwall.replay import RaceData, time_of_lap, track_status

DRY = {"SOFT", "MEDIUM", "HARD"}

# Frozen pit-loss parameters for SC and VSC conditions
K = {"SC": 1.50, "VSC": 1.38}

# race: (pit lane seconds, on-track seconds for the same stretch)
TRACK = {
    "2024_bahrain": (24.7, 5.0),   "2023_monza": (24.6, 4.8),
    "2023_abudhabi": (21.8, 5.2),  "2024_spain": (22.7, 4.7),
    "2023_singapore": (29.9, 6.1), "2024_monaco": (24.2, 8.1),
    "2024_brazil": (25.3, 6.4),    "2024_britain": (28.4, 12.6),
    "2023_japan": (23.5, 5.4), "2023_austria": (21.9, 4.4), "2024_imola": (30.2, 6.6),
    "2025_austin": (25.1, 5.9), "2023_hungary": (22.1, 4.9), "2025_brazil": (23.4, 5.6),
    "2024_austin": (24.4, 5.8), "2025_canada": (18.2, 6.1),
}


def pit_loss(race: str, status: str, green_loss: float) -> float:
    """Seconds lost by pitting. status is GREEN, SC or VSC."""
    if status == "GREEN":
        return green_loss
    lane, track_seg = TRACK[race]
    return min(green_loss, lane - K[status] * track_seg)


def lap_time(model: PaceModel, drv: int, lap: int, age: float, comp: str) -> float:
    if comp in model.comps:
        return float(model.predict(drv, lap, age, comp)[0])
    # Compound nobody had run yet: offset difference (0 for default) plus prior wear
    base = float(model.predict(drv, lap, 0, model.comps[0])[0])
    off = model.offset.get(comp, 0.0) - model.offset.get(model.comps[0], 0.0) if model.offset else 0.0
    return base + off + model.wear[comp] * age


def lap_status(data: RaceData, lap: int) -> str:
    seen = {track_status(data.rc, time_of_lap(data, n)) for n in (lap - 1, lap)}
    for status in ("RED", "SC", "VSC"):
        if status in seen:
            return status
    return "GREEN"


def position(laps: pd.DataFrame, drv: int, lap: int, t) -> int:
    """Place on the road if `drv` completes lap `lap` at time t."""
    rivals = laps[(laps["driver_number"] != drv) & (laps["lap_number"] == lap)]
    return 1 + int((rivals["lap_end_time"] < t).sum())


def actual_stops(mine: pd.DataFrame, start: int) -> dict[int, tuple[str, float]]:
    """Return {pit_lap: (new_compound, tyre_age)} for stops on or after `start`."""
    mine = mine.sort_values("lap_number")
    after = mine.shift(-1)
    stops = after["stint_number"].notna() & (after["stint_number"] != mine["stint_number"])
    return {
        int(lap): (new.compound, new.tyre_age)
        for lap, new in zip(mine.loc[stops, "lap_number"], after[stops].itertuples())
        if lap >= start
    }


def fit_at_lap(ready_race: pd.DataFrame, start: int, drv: int) -> PaceModel:
    """Fit default PaceModel using only clean dry laps up to `start`."""
    train = ready_race[ready_race["is_clean_dry_lap"] & (ready_race["lap_number"] <= start)]
    train = train.dropna(subset=["lap_duration", "tyre_age", "compound"])
    model = PaceModel.from_file().fit(train)
    if drv not in model.drivers:
        raise ValueError(f"Too few clean laps for driver {drv} by lap {start}; choose a later lap.")
    return model


def load_green_pit_loss(race: str) -> float:
    with open(PROCESSED_DIR / "pit_loss.json", encoding="utf-8") as f:
        return float(json.load(f)["per_race"][race])


def simulate(data: RaceData, ready: pd.DataFrame, model: PaceModel, drv: int,
             start: int, plan: dict[int, tuple[str, float]], green_loss: float):
    mine = data.laps[data.laps["driver_number"] == drv].set_index("lap_number")
    if start not in mine.index or pd.isna(mine.loc[start, "lap_end_time"]):
        raise ValueError(f"Driver {drv} has no completed lap {start}.")
    last = int(mine["lap_end_time"].dropna().index.max())
    if start >= last:
        raise ValueError(f"Lap {start} is already the driver's final lap ({last}).")
    t = mine.loc[start, "lap_end_time"]
    comp, age = mine.loc[start, "compound"], mine.loc[start, "tyre_age"]

    for lap in range(start + 1, last + 1):
        if lap - 1 in plan:                        # out-lap on the new set
            comp, age = plan[lap - 1]
        else:
            age += 1
        status = lap_status(data, lap)
        if status == "RED":
            raise ValueError(f"Red flag on lap {lap}: not supported.")
        if status == "GREEN":
            secs = lap_time(model, drv, lap, age, comp)
        else:                                      # run at the field's pace
            field = ready[(ready["lap_number"] == lap) & ~ready["is_pit_in_lap"]
                          & ~ready["is_pit_out_lap"]]
            secs = float(field["lap_duration"].median())
        if lap in plan:                            # in-lap: charge the stop
            secs += pit_loss(data.race, status, green_loss)
        if pd.isna(secs):
            raise ValueError(f"No lap time for lap {lap}.")
        t += pd.Timedelta(seconds=secs)
    return last, t


def pit_window_options(data: RaceData, ready: pd.DataFrame, model: PaceModel,
                       drv: int, start: int, green_loss: float,
                       compounds=None) -> list[tuple]:
    """Evaluate staying out and every legal 1-stop option after `start`.

    Returns sorted list of (finish_time, label, pit_lap, compound) where
    pit_lap and compound are None for 'stay out'.
    """
    mine = data.laps[data.laps["driver_number"] == drv]
    used = set(mine.loc[mine["lap_number"] <= start, "compound"])
    last = int(mine.dropna(subset=["lap_end_time"])["lap_number"].max())
    target_comps = sorted(DRY) if compounds is None else sorted(compounds)

    options = [("stay out", {}, None, None)] + [
        (f"pit lap {lap} for {c}", {lap: (c, 0)}, lap, c)
        for lap in range(start + 1, last - 1) for c in target_comps
    ]

    results = []
    for name, plan, lap, comp in options:
        all_comps = used | {c for c, _ in plan.values()}
        if len(all_comps & DRY) < 2:          # dry races require two compounds
            continue
        _, finish = simulate(data, ready, model, drv, start, plan, green_loss)
        results.append((finish, name, lap, comp))
    results.sort(key=lambda x: x[0])
    return results
