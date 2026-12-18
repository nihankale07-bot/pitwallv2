"""Per-lap trace wrapper replicating pitwall.ghost.simulate() exactly."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
SCRIPTS_DIR = ROOT / "scripts"
for p in (str(SRC_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from pitwall.ghost import lap_status, lap_time, pit_loss  # noqa: E402
from pitwall.pace_model import PaceModel  # noqa: E402
from pitwall.replay import RaceData  # noqa: E402

SC_WINDOW = 8  # matches monte_carlo.WINDOW


def resolve_flexible_pit_lap(data: RaceData, start: int, planned_lap: int) -> int:
    """Apply scripts/backtest.py 'sooner if SC/VSC' rule using real race status."""
    return next(
        (
            n
            for n in range(max(start + 1, planned_lap - SC_WINDOW), planned_lap)
            if lap_status(data, n) in ("SC", "VSC")
        ),
        planned_lap,
    )


def plan_from_option(data: RaceData, start: int, option: str) -> tuple[dict[int, tuple[str, float]], int | None, str | None, bool]:
    """Parse a monte_carlo option string into a ghost.simulate() plan dict.

    Returns (plan, resolved_pit_lap, compound, used_early_sc).
    """
    opt = option.strip()
    if opt == "stay out":
        return {}, None, None, False

    flexible = opt.endswith(", sooner if SC/VSC")
    base = opt.replace(", sooner if SC/VSC", "").strip()
    parts = base.split()
    if len(parts) != 3 or parts[0] != "lap":
        raise ValueError(f"Unrecognized strategy option: {option}")
    planned_lap = int(parts[1])
    comp = parts[2].upper()
    resolved_lap = resolve_flexible_pit_lap(data, start, planned_lap) if flexible else planned_lap
    return {resolved_lap: (comp, 0)}, resolved_lap, comp, (flexible and resolved_lap < planned_lap)


def simulate_trace(
    data: RaceData,
    ready: pd.DataFrame,
    model: PaceModel,
    drv: int,
    start: int,
    plan: dict[int, tuple[str, float]],
    green_loss: float,
) -> dict:
    """Replicate ghost.simulate() loop and return per-lap durations, pit laps, and finish_timestamp."""
    mine = data.laps[data.laps["driver_number"] == drv].set_index("lap_number")
    if start not in mine.index or pd.isna(mine.loc[start, "lap_end_time"]):
        raise ValueError(f"Driver {drv} has no completed lap {start}.")
    last = int(mine["lap_end_time"].dropna().index.max())
    if start >= last:
        raise ValueError(f"Lap {start} is already the driver's final lap ({last}).")

    t = mine.loc[start, "lap_end_time"]
    comp, age = mine.loc[start, "compound"], mine.loc[start, "tyre_age"]
    t0 = data.laps["date_start"].dropna().min()

    lap_rows = []
    pit_laps = []
    compounds = []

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
            field = ready[
                (ready["lap_number"] == lap)
                & ~ready["is_pit_in_lap"]
                & ~ready["is_pit_out_lap"]
            ]
            secs = float(field["lap_duration"].median())
        is_pit = lap in plan
        if is_pit:                                 # in-lap: charge the stop
            secs += pit_loss(data.race, status, green_loss)
            pit_laps.append(lap)
        if pd.isna(secs):
            raise ValueError(f"No lap time for lap {lap}.")

        t_prev = t
        t = t + pd.Timedelta(seconds=secs)
        compounds.append(str(comp))
        lap_rows.append(
            {
                "lap": int(lap),
                "duration_s": float(secs),
                "compound": str(comp),
                "tyre_age": int(round(float(age))),
                "is_pit": bool(is_pit),
                "status": status,
                "start_ms": int(round((t_prev.value - t0.value) / 1e6)),
                "end_ms": int(round((t.value - t0.value) / 1e6)),
            }
        )

    return {
        "last_lap": last,
        "finish_timestamp": t,
        "finish_ms": int(round((t.value - t0.value) / 1e6)),
        "pit_laps": pit_laps,
        "compounds": compounds,
        "laps": lap_rows,
    }
