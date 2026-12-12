import functools

import numpy as np
import pandas as pd
import pytest

from pitwall.ingest import load_race_config
from pitwall.replay import RaceData, get_state, time_of_lap

RACES = [r["label"] for r in load_race_config()]
LAPS = [1, 2, 10, 20, 30, 40, 50]
OFFSETS_S = [0, 37, 75]        # at the line, and part-way through the lap


@functools.lru_cache(maxsize=None)
def _data(race):
    return RaceData.load(race)


def _times(data):
    out = []
    for lap in LAPS:
        t0 = time_of_lap(data, lap)
        if pd.isna(t0):
            continue
        out += [t0 + pd.Timedelta(seconds=s) for s in OFFSETS_S]
    return out


def _race_equal(a, b):
    assert a.keys() == b.keys()
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, float) and isinstance(y, float) and np.isnan(x) and np.isnan(y):
            continue
        assert x == y, f"{k}: {x} != {y}"


@pytest.mark.parametrize("race", RACES)
def test_no_future_data_in_state(race):
    data = _data(race)
    times = _times(data)
    assert times, "no checkpoint times found"
    for T in times:
        full_d, full_r = get_state(data, T)
        cut_d, cut_r = get_state(data.truncated(T), T)
        pd.testing.assert_frame_equal(full_d, cut_d)
        _race_equal(full_r, cut_r)


@pytest.mark.parametrize("race", RACES)
def test_leader_lap_matches(race):
    data = _data(race)
    for lap in (2, 10, 20):
        _, r = get_state(data, time_of_lap(data, lap))
        assert r["leader_laps_done"] == lap


def _leaky_count(data, T):
    """Deliberately LEAKY: counts laps with a known duration, including unfinished ones."""
    started = data.laps[data.laps["date_start"] <= T]
    return int(started["lap_duration"].notna().sum())


def test_the_test_catches_a_leak():
    """Proof the leakage check works: a function that peeks at the future must fail it."""
    data = _data("2024_bahrain")
    T = time_of_lap(data, 20) + pd.Timedelta(seconds=37)
    assert _leaky_count(data, T) != _leaky_count(data.truncated(T), T)

from pitwall.replay import lap_chart


@pytest.mark.parametrize("race", RACES)
def test_lap_chart_no_future_data(race):
    data = _data(race)
    for T in _times(data):
        full = lap_chart(data, T)
        cut = lap_chart(data.truncated(T), T)
        pd.testing.assert_frame_equal(full, cut)


@pytest.mark.parametrize("race", RACES)
def test_interval_is_difference_of_gaps(race):
    data = _data(race)
    ch = lap_chart(data, data.laps["lap_end_time"].max())
    ch["expected"] = ch.groupby("lap_number")["gap_to_first"].diff()
    both = ch.dropna(subset=["interval_ahead", "expected"])
    assert np.allclose(both["interval_ahead"], both["expected"], atol=1e-6)