"""PITWALL — Replay-first F1 race strategy simulator UI."""
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import pandas as pd
import streamlit as st

from pitwall.clean import PROCESSED_DIR
from pitwall.ghost import (
    DRY,
    actual_stops,
    fit_at_lap,
    load_green_pit_loss,
    pit_window_options,
    position,
    simulate,
)
from pitwall.ingest import load_race_config
from pitwall.replay import RaceData, get_state, lap_chart, time_of_lap

st.set_page_config(page_title="PITWALL Strategy Simulator", layout="wide")


@st.cache_data
def get_eligible_races() -> list[str]:
    return [
        r["label"]
        for r in load_race_config()
        if not r.get("holdout")
        and "wet" not in r.get("expected", "")
        and "red_flag" not in r.get("expected", "")
    ]


@st.cache_resource
def load_race_bundle(race: str):
    data = RaceData.load(race)
    ready_all = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    ready = ready_all[ready_all["race"] == race].copy()
    ready["driver_number"] = ready["driver_number"].astype("int64")
    green_loss = load_green_pit_loss(race)
    return data, ready, green_loss


def confidence_label(lap: int) -> tuple[str, str]:
    if lap < 25:
        return "Low", "Below lap 25: few clean laps and stints seen so far."
    if lap < 35:
        return "Medium", "Laps 25–34: moderate data for driver pace and wear."
    return "Higher", "Lap 35+: most drivers have completed at least one stint."


st.title("PITWALL — Replay-First F1 Strategy Simulator")

races = get_eligible_races()
if not races:
    st.error("No eligible development races found in config/races.yaml.")
    st.stop()

with st.sidebar:
    st.header("Race & Fork Lap")
    race = st.selectbox("Development race", races, index=0)
    data, ready, green_loss = load_race_bundle(race)

    drivers_df = (
        data.laps[["driver_number", "name_acronym", "team_name"]]
        .drop_duplicates("driver_number")
        .sort_values("name_acronym")
    )
    acronyms = drivers_df["name_acronym"].tolist()
    default_drv_idx = acronyms.index("VER") if "VER" in acronyms else 0
    code = st.selectbox("Driver", acronyms, index=default_drv_idx)
    drv = int(drivers_df.loc[drivers_df["name_acronym"] == code, "driver_number"].iloc[0])

    max_lap = int(data.laps["lap_number"].max())
    default_lap = min(35, max(1, max_lap - 1))
    current_lap = st.slider("Current lap (fork lap)", min_value=1, max_value=max(1, max_lap - 1), value=default_lap)

    conf, conf_desc = confidence_label(current_lap)
    st.markdown(f"**Model confidence:** `{conf}`")
    st.caption(conf_desc)

    st.divider()
    st.subheader("Known Limitations")
    st.markdown(
        "- No traffic modeling\n"
        "- No safety-car bunching\n"
        "- Straight-line tyre wear\n"
        "- Compound comparisons unreliable\n"
        "- Green pit loss uses hindsight"
    )

# ---- Live Race State & Lap Chart at `current_lap` (no future leakage) ----
T = time_of_lap(data, current_lap)
if pd.isna(T):
    st.error(f"No completed lap {current_lap} found in {race}.")
    st.stop()

state_df, race_state = get_state(data, T)
chart_df = lap_chart(data, T)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Track Status", race_state["track_status"])
m2.metric("Leader Laps Done", race_state["leader_laps_done"])
m3.metric("Model Confidence", conf)
m4.metric("Green Pit Loss (s)", f"{green_loss:.2f}")

tab_state, tab_whatif, tab_window = st.tabs(
    ["Race State & Lap Chart", "Actual Replay vs What-If", "Pit Window"]
)

with tab_state:
    st.subheader(f"Race State at End of Lap {current_lap}")
    st.caption(f"Timestamp: {race_state['T']} | Track: {race_state['track_temp']:.1f}°C | Air: {race_state['air_temp']:.1f}°C")
    st.dataframe(
        state_df[
            [
                "position",
                "name_acronym",
                "team_name",
                "current_lap",
                "laps_done",
                "compound",
                "tyre_age_at_lap_start",
                "stops_made",
                "last_lap_time",
            ]
        ],
        width="stretch",
    )

    st.subheader("Lap Chart (Gap to Leader, seconds)")
    if chart_df.empty:
        st.info("No completed laps available yet.")
    else:
        top_drivers = state_df["name_acronym"].head(10).tolist()
        if code not in top_drivers:
            top_drivers.append(code)
        pivot = (
            chart_df[chart_df["name_acronym"].isin(top_drivers)]
            .pivot_table(index="lap_number", columns="name_acronym", values="gap_to_first")
        )
        st.line_chart(pivot)
        latest_chart = chart_df[chart_df["lap_number"] == chart_df["lap_number"].max()]
        st.dataframe(
            latest_chart[["cross_order", "name_acronym", "lap_number", "gap_to_first", "interval_ahead"]],
            width="stretch",
            hide_index=True,
        )

# ---- Fit PaceModel at `current_lap` ----
model = None
fit_error = None
try:
    model = fit_at_lap(ready, current_lap, drv)
except ValueError as e:
    fit_error = str(e)

mine = data.laps[data.laps["driver_number"] == drv].sort_values("lap_number")
last_completed = int(mine["lap_end_time"].dropna().index.max())

with tab_whatif:
    st.subheader(f"Actual Strategy Replay vs What-If — {code} from Lap {current_lap}")
    if fit_error:
        st.warning(fit_error)
    else:
        actual = actual_stops(mine, current_lap)
        if current_lap in actual:
            st.warning(f"{code} pitted on lap {current_lap}; choose another fork lap.")
        elif not {c for c, _ in actual.values()} <= DRY:
            st.warning("Wet tyres are not supported.")
        else:
            try:
                last, sim_t = simulate(data, ready, model, drv, current_lap, actual, green_loss)
                real_t = mine.set_index("lap_number").loc[last, "lap_end_time"]
                err_s = (sim_t - real_t).total_seconds()
                err_per_lap = err_s / (last - current_lap)
                real_pos = position(data.laps, drv, last, real_t)
                replay_pos = position(data.laps, drv, last, sim_t)

                c1, c2, c3 = st.columns(3)
                c1.metric("REAL Finish", f"P{real_pos}")
                c2.metric("REPLAY Finish", f"P{replay_pos}", delta=f"{err_s:+.1f}s ({err_per_lap:+.3f}s/lap)", delta_color="off")
                c3.metric("Actual Stops After Fork", str({k: v[0] for k, v in actual.items()}) if actual else "None")

                st.divider()
                st.markdown("**Build What-If Strategy**")
                n_stops = st.number_input("Number of pit stops after fork lap", min_value=0, max_value=3, value=1, step=1)
                whatif_plan = {}
                comp_choices = sorted(DRY)
                for i in range(int(n_stops)):
                    sc1, sc2 = st.columns(2)
                    default_stop = min(current_lap + 2 + i * 10, last - 1)
                    stop_lap = sc1.number_input(
                        f"Stop {i + 1} lap",
                        min_value=current_lap,
                        max_value=max(current_lap, last - 1),
                        value=default_stop,
                        key=f"stop_lap_{i}",
                    )
                    stop_comp = sc2.selectbox(
                        f"Stop {i + 1} compound",
                        comp_choices,
                        index=comp_choices.index("MEDIUM") if "MEDIUM" in comp_choices else 0,
                        key=f"stop_comp_{i}",
                    )
                    whatif_plan[int(stop_lap)] = (stop_comp, 0)

                _, alt_t = simulate(data, ready, model, drv, current_lap, whatif_plan, green_loss)
                alt_pos = position(data.laps, drv, last, alt_t)
                delta_vs_replay = (alt_t - sim_t).total_seconds()

                w1, w2 = st.columns(2)
                w1.metric("WHAT-IF Finish", f"P{alt_pos}")
                w2.metric("Delta vs Replay (negative = faster)", f"{delta_vs_replay:+.1f}s")

                summary = pd.DataFrame(
                    [
                        {"Strategy": "REAL", "Position": f"P{real_pos}", "Delta vs Replay": f"{-err_s:+.1f}s"},
                        {"Strategy": "REPLAY", "Position": f"P{replay_pos}", "Delta vs Replay": "+0.0s"},
                        {"Strategy": "WHAT-IF", "Position": f"P{alt_pos}", "Delta vs Replay": f"{delta_vs_replay:+.1f}s"},
                    ]
                )
                st.dataframe(summary, width="stretch", hide_index=True)
            except ValueError as e:
                st.warning(str(e))

with tab_window:
    st.subheader(f"One-Stop Pit Window — {code} from Lap {current_lap}")
    if fit_error:
        st.warning(fit_error)
    else:
        chosen_comp = st.selectbox("Target compound", ["MEDIUM", "HARD", "SOFT"], index=0)
        try:
            all_results = pit_window_options(data, ready, model, drv, current_lap, green_loss)
            if not all_results:
                st.info("No legal one-stop or stay-out options available.")
            else:
                overall_best = all_results[0][0]
                comp_rows = [r for r in all_results if r[3] == chosen_comp]
                stay_rows = [r for r in all_results if r[1] == "stay out"]

                if not comp_rows:
                    st.warning(f"No legal one-stop options for {chosen_comp} (check two-compound rule or remaining laps).")
                else:
                    best_comp_t = comp_rows[0][0]
                    rows = []
                    for rank, (finish, name, pit_lap, comp) in enumerate(comp_rows, start=1):
                        rows.append(
                            {
                                "Rank": rank,
                                "Pit Lap": pit_lap,
                                "Compound": comp,
                                f"+s vs Best {chosen_comp}": round((finish - best_comp_t).total_seconds(), 1),
                                "+s vs Overall Best": round((finish - overall_best).total_seconds(), 1),
                            }
                        )
                    df_win = pd.DataFrame(rows)
                    st.dataframe(df_win, width="stretch", hide_index=True)
                    st.bar_chart(df_win.set_index("Pit Lap")["+s vs Overall Best"])

                if stay_rows:
                    st.info(f"(stay out): +{(stay_rows[0][0] - overall_best).total_seconds():.1f}s vs overall best ({all_results[0][1]})")
        except ValueError as e:
            st.warning(str(e))
