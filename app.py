"""PITWALL replay UI.  Run from the pitwall folder:
   .\\.venv\\Scripts\\python.exe -m streamlit run app.py
"""
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]

from ghost import (DRY, PROCESSED_DIR, PaceModel, RaceData, lap_time, position,
                   simulate)
from monte_carlo import rank
from pitwall.ingest import load_race_config
from pitwall.replay import get_state, lap_chart, time_of_lap

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]


def stop_here(message):
    st.error(message)
    st.stop()


@st.cache_resource
def load(race):
    data = RaceData.load(race)
    ready = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready = ready[ready["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    green = json.loads((PROCESSED_DIR / "pit_loss.json").read_text())["per_race"][race]
    return data, ready, green


@st.cache_resource
def fit(race, start):
    ready = load(race)[1]
    train = ready[ready["is_clean_dry_lap"] & (ready["lap_number"] <= start)]
    train = train.dropna(subset=["lap_duration", "tyre_age", "compound"])
    if not (train["driver_number"].value_counts() >= 8).any():
        return None                        # nobody has enough clean laps yet
    return PaceModel.from_file().fit(train)


@st.cache_data
def monte_carlo(race, code, start):
    return rank(race, code, start)


st.set_page_config(page_title="PITWALL", layout="wide")
st.title("PITWALL")

# Development races only: no hold-outs, wet races or red flags
races = [r["label"] for r in load_race_config() if not r.get("holdout")
         and not any(w in r.get("expected", "") for w in ("wet", "red"))]
race = st.sidebar.selectbox("Race", races)
data, ready, green = load(race)
codes = sorted(data.laps["name_acronym"].dropna().unique())
code = st.sidebar.selectbox("Driver", codes)
mine = data.laps[data.laps["name_acronym"] == code].sort_values("lap_number")
drv = int(mine["driver_number"].iloc[0])
done = mine.dropna(subset=["lap_end_time"]).set_index("lap_number")
if done.empty or done.index.max() < 12:
    stop_here(f"{code} completed too few laps to simulate. Choose another driver.")
last = int(done.index.max())
start = st.sidebar.slider("Current lap", 8, last - 3, min(20, last - 3))

level = "Low" if start < 25 else "Medium" if start < 35 else "Higher"
note = {"Low": st.sidebar.error, "Medium": st.sidebar.warning, "Higher": st.sidebar.info}
note[level](f"Forecast confidence: {level.lower()}")

# ---- what the pitwall knows right now ----
T = time_of_lap(data, start)
state, info = get_state(data, T)
chart = lap_chart(data, T).sort_values("lap_number").groupby("driver_number").tail(1)
board = state.join(chart.set_index("driver_number")[["gap_to_first", "interval_ahead"]])
st.subheader(f"Lap {start}, track status {info['track_status']}")
st.dataframe(board[["position", "name_acronym", "laps_done", "compound",
                    "tyre_age_at_lap_start", "stops_made", "last_lap_time",
                    "gap_to_first", "interval_ahead"]],
             hide_index=True)
st.caption("Gaps are measured at each driver's last completed lap.")

with st.expander("What this simulator cannot do yet"):
    st.markdown(
        "- It ignores traffic and safety-car bunching.\n"
        "- Tyre wear is a straight line, with no sudden drop-off.\n"
        "- Compound comparisons are unreliable.\n"
        "- Green-flag pit loss uses stops from the whole race (hindsight).\n"
        "- What-ifs replay rivals and safety cars as they really happened.")

# ---- simulator ----
if start not in done.index:
    stop_here(f"No finish time for {code} on lap {start}. Move the slider.")
model = fit(race, start)
if model is None or drv not in model.drivers:
    stop_here(f"Too few clean laps for {code} by lap {start}. Choose a later lap.")


def run(plan):
    try:
        return simulate(data, ready, model, drv, start, plan, green)[1]
    except SystemExit as e:
        stop_here(str(e))


after = mine.shift(-1)
changed = after["stint_number"].notna() & (after["stint_number"] != mine["stint_number"])
actual = {int(lap): (new.compound, new.tyre_age) for lap, new in
          zip(mine.loc[changed, "lap_number"], after[changed].itertuples())
          if lap >= start}
used = set(mine.loc[mine["lap_number"] <= start, "compound"])
rec_tab, whatif_tab, window_tab, model_tab = st.tabs(
    ["Recommendation", "What-if", "Pit window", "Model"])

with rec_tab:
    if start in actual:
        st.info(f"{code} really pitted on lap {start}. Move the slider.")
    else:
        table, share = monte_carlo(race, code, start)
        fixed = table[~table.index.str.contains("sooner")]
        best = fixed.index[0]
        if best == "stay out":
            st.subheader("Plan A: stay out")
        else:
            comp = best.split()[2]
            near = [int(n.split()[1]) for n, v in fixed["average"].items()
                    if n.endswith(comp) and v - fixed["average"].iloc[0] <= 0.5]
            st.subheader(f"Plan A: pit between lap {min(near)} and {max(near)}")
            sooner = f"{best}, sooner if SC/VSC"
            gain = fixed.loc[best, "with_SC"] - table.loc[sooner, "with_SC"]
            if gain > 0.3:
                st.write(f"**Plan B:** if a safety car or VSC appears up to 8 laps before "
                         f"lap {best.split()[1]}, stop then. Worth about {gain:.1f} s.")
            else:
                st.write("**Plan B:** an early safety car does not change the plan.")
            st.caption(f"Model's tyre choice: {comp}. Treat the compound as unreliable.")
        st.caption(f"2,000 simulated futures, {share:.0%} with an SC or VSC. "
                   f"Confidence: {level.lower()}. Time only, no traffic.")
        st.dataframe(table.head(8).round(1))

with model_tab:
    st.write("What the ridge regression model believes at this lap.")
    learned = []
    for c in COMPOUNDS:
        a, b = (lap_time(model, drv, start, age, c) for age in (0, 1))
        learned.append({"Tyre": c, "Wear, s per lap of age": round(b - a, 3),
                        "Source": "learned here" if c in model.comps else "borrowed"})
    st.dataframe(pd.DataFrame(learned), hide_index=True)
    laps = ready[(ready["driver_number"] == drv) & ready["is_clean_dry_lap"]].dropna(
        subset=["lap_duration", "tyre_age", "compound"])
    chart_data = pd.DataFrame(
        {"Real": laps["lap_duration"].to_numpy(),
         "Predicted": [lap_time(model, drv, r.lap_number, r.tyre_age, r.compound)
                       for r in laps.itertuples()]},
        index=pd.Index(laps["lap_number"].to_numpy(), name="Lap"))
    st.line_chart(chart_data)
    st.caption(f"Up to lap {start} the model was fitted to these laps. After it, "
               "the line is a forecast, checked against what really happened.")

with whatif_tab:
    count = st.radio("Stops from here", [0, 1, 2], index=1, horizontal=True)
    plan = {}
    for i in range(count):
        a, b = st.columns(2)
        lap = a.number_input(f"Stop {i + 1}: pit at end of lap", start + 1, last - 1,
                             min(start + 5 + 15 * i, last - 1), key=f"lap{i}{race}{start}")
        comp = b.selectbox(f"Stop {i + 1}: new tyres", COMPOUNDS, index=2, key=f"c{i}")
        plan[int(lap)] = (comp, 0)
    if start in actual:
        st.info(f"{code} really pitted on lap {start}. Move the slider to compare.")
    elif not {c for c, _ in actual.values()} <= DRY:
        st.info("The actual strategy used non-dry tyres, so it cannot be replayed.")
    elif len(plan) < count:
        st.warning("Put the two stops on different laps.")
    elif st.button("Simulate"):
        if len((used | {c for c, _ in plan.values()}) & DRY) < 2:
            st.warning("This plan breaks the two-compound rule.")
        replay, alt = run(actual), run(plan)
        real = done.loc[last, "lap_end_time"]
        cols = st.columns(3)
        for col, name, t in zip(cols, ["Real result", "Replay of real strategy",
                                       "Your strategy"], [real, replay, alt]):
            col.metric(name, f"P{position(data.laps, drv, last, t)}")
        diff = (alt - replay).total_seconds()
        st.write(f"Your strategy is **{abs(diff):.1f} s "
                 f"{'faster' if diff < 0 else 'slower'}** than the replay.")
        st.caption(f"Replay differs from reality by "
                   f"{(replay - real).total_seconds():+.1f} s. Smaller differences "
                   f"than that between strategies mean little.")

with window_tab:
    comp = st.selectbox("Tyres for one more stop", COMPOUNDS, index=2)
    if st.button("Rank pit laps"):
        options = {}
        if len(used & DRY) >= 2:
            options["Stay out"] = {}
        if len((used | {comp}) & DRY) >= 2:
            options.update({f"Lap {n}": {n: (comp, 0)}
                            for n in range(start + 1, last - 1)})
        if not options:
            stop_here("Choose a different compound to meet the two-compound rule.")
        finish = pd.Series({k: run(p) for k, p in options.items()}).sort_values()
        table = (finish - finish.iloc[0]).dt.total_seconds().round(1)
        st.dataframe(table.rename("Seconds behind best").rename_axis("Pit at end of"),
)