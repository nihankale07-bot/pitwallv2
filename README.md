# PITWALL

A replay-first Formula 1 strategy simulator built on public timing data. Pick a race, a driver and a lap, see what was known at that moment, then test pit strategies.

It runs on a home PC using historic data from [OpenF1](https://openf1.org). It is an unofficial student project, not affiliated with Formula 1.

## What it does

- **Replay:** rebuilds the race state at any lap using only data available by then. Tests check that future data cannot leak into the state.
- **Recommendation:** ranks one-stop plans across 2,000 simulated futures, with a fallback plan for a safety car.
- **What-if:** simulates your own pit laps and tyres while rivals replay their real laps.
- **Model view:** shows learned or borrowed tyre wear, and predicted against real lap times.

## How it works

| Part | Method |
|---|---|
| Pace model | Ridge regression (lambda 30) on driver level, lap number, tyre age and compound, shrunk toward values from other races |
| Pit cost, green | Measured from real stops |
| Pit cost, SC/VSC | Pit lane time minus `k` × on-track time, with `k` = 1.50 (SC) and 1.38 (VSC) |
| Monte Carlo | Random safety cars, VSCs, stop-time noise and tyre-wear error. Every plan faces the same futures |
| Ghost field | One driver is simulated, everyone else replays real laps |

## Results

Eleven races: eight for development and three held out (Japan 2023, Austria 2023, Imola 2024).

### Lap-time prediction, next 10 laps

| | Model, median error (s/lap) | Baseline: recent laps |
|---|---|---|
| Development | 0.468 | 0.629 |
| Hold-out | 0.464 | 0.593 |

On the hold-outs the model beat the baseline in 11 of 12 cases.

### Replay to the finish

Typical error on four dry development races, borrowing values only from other development races:

| Forecast from | Error (s/lap) |
|---|---|
| Lap 15 | 0.48 |
| Lap 25 | 0.31 |
| Lap 35 | 0.20 |

### Strategy backtest

Does the recommendation make the same pit-or-stay call as the team? The pass marks, set beforehand, were at least 70% agreement and a median pit-lap gap of 5 laps or less. The baseline is the better of "always pit" and "always stay".

| Races | Decision lap | Cases | Same call | Baseline | Pit-lap gap |
|---|---|---|---|---|---|
| Development | 25 | 96 | 88% | 76% | 3 |
| Development | 35 | 92 | 85% | 52% | 3 |
| Hold-out | 25 | 49 | 84% | 84% | **6 (fail)** |
| Hold-out | 35 | 53 | **68% (fail)** | 51% | 2 |

Agreement with a team is not proof that a call was optimal.

**Where it fails**

- **Imola (hold-out):** at lap 35 it advised a stop for 95% of drivers, while 25% of teams stopped. At lap 25 agreement was 61%.
- **Singapore (development):** 67% at lap 35 and 61% at lap 25, with a 17-lap gap at lap 25.
- **Hold-out, lap 25:** it said "pit" every time, so it added nothing over the baseline.

The causes have not been tested. Missing traffic effects and straight-line tyre wear are candidates.

## Limitations

- No fuel, tyre temperature or energy-recovery data.
- No traffic, overtaking difficulty or safety-car bunching.
- Tyre wear is linear, with no sudden drop-off.
- Compound comparisons are unreliable, especially for compounds not yet run in the race.
- Monte Carlo ranks plans by time, not finishing position, and only considers up to one more stop.
- The wear uncertainty in Monte Carlo is an assumed value.
- The SC/VSC pit model was chosen using Singapore data and has little independent validation.
- Safety-car rates come from a 70-race study (2023–2025) that was not restricted to development races.
- Development backtests are partly in-sample: borrowed values and pit costs can include the race being tested.
- Hold-out races use the typical development pit loss. Their pit lane timings were measured from their own stops.
- Wet and red-flag races are not supported by the simulator.

## Running it

Windows PowerShell, from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install pandas numpy pyarrow pyyaml pytest streamlit

.\.venv\Scripts\python.exe scripts\run_pipeline.py
.\.venv\Scripts\python.exe scripts\pit_loss.py
.\.venv\Scripts\python.exe scripts\freeze_pace.py

.\.venv\Scripts\python.exe -m streamlit run app.py
```

Tests and backtest:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\backtest.py 35
```

`backtest.py` as committed for the final test runs on the hold-out races. To backtest the development races, change `r.get("holdout")` back to `not r.get("holdout")`. A fresh setup also needs the three hold-out races added to `per_race` in the processed `pit_loss.json`, using `pooled_median`.

## Project layout

```
app.py          Streamlit interface
config/         Race list
src/pitwall/    Data pipeline, replay engine, pace model
scripts/        Simulators, studies and evaluation
tests/          Future-data leakage tests
```