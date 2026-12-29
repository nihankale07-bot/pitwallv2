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
## Validation on unseen races (v1, frozen)

After v1 failed some marks on its first hold-outs (Japan 2023, Austria 2023, Imola 2024), I did not tune on them. I picked five new unseen races with a seeded script (2023 Hungary, 2024 Austin, 2025 Austin, 2025 Brazil, 2025 Canada), wrote the pass rules in `HOLDOUT_V2.md` before running anything, and ran v1 unchanged. One rule was revised before any backtest ran (see HOLDOUT_V2.md).

**Next-10-laps prediction error (pooled): v1 0.476 s/lap vs naive 0.631.** Better in all 5 races.

**Pit/stay call vs the team's real call** (marks: same call at least 70% and median pit-lap gap at most 5 laps, at both lap 25 and lap 35):

| Decision lap | Same call | Median gap | Best constant call (hindsight) |
|---|---|---|---|
| 25 | 95% | 5.0 laps | 89% |
| 35 | 89% | 3.5 laps | 82% |

Both marks passed. Per race the picture is mixed: v1 is ahead of the constant baseline in Austin 2024 and 2025 and behind it in Hungary at both laps.

**Caveats**
- Canada has only 3 usable cases per lap (the simulator has no lap time for lap 67 of 70 for the other 17 drivers), so the decision result rests on four races and about 70 cases per lap, which are correlated.
- The lap-25 gap is exactly at the threshold (5.0); Hungary (7.0) and Brazil (5.5) are above it individually.
- Pit loss and the pit-lane track segment are measured from each race's own data, a mild look-ahead on a single number per race.
- On the first hold-outs v1 failed the lap-25 gap and the lap-35 same-call marks. The new races do not erase that result.

**Ideas tested and rejected on the development races (rules set in advance)**
- Tyre-wear curvature: 0.7% error gain against 3% required.
- Traffic: traffic laps only 0.056 s worse than free-air laps.
- Remaining lap-time error is close to a noise ceiling: walk-forward error is only 12-15% above a hindsight in-sample fit in the cleaner races.

## Web UI (`webapp/`)

### Start API + UI (PowerShell)

Install backend and frontend dependencies (one-time):

```powershell
.\.venv\Scripts\python.exe -m pip install -r webapp\requirements.txt
Set-Location webapp\ui; npm.cmd install; npm.cmd run build; Set-Location ..\..
```

Start the API and built UI together with one command:

```powershell
.\.venv\Scripts\python.exe -m uvicorn webapp.api.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000`. (For Vite dev mode with hot reload: `Start-Process .\.venv\Scripts\python.exe -ArgumentList "-m uvicorn webapp.api.main:app --host 127.0.0.1 --port 8000"; Set-Location webapp\ui; npm.cmd run dev`.)

### Rebuilding replay data from scratch

The compact replay bundles (`data/processed/replay/*.json.gz`) and raw OpenF1 location caches (`data/raw/*/location_cache/`) are gitignored. On a fresh clone, build them for a race or all 12 in-scope races:

```powershell
.\.venv\Scripts\python.exe webapp\pipeline\fetch_replay.py fetch 2025_austin
.\.venv\Scripts\python.exe webapp\pipeline\fetch_replay.py build 2025_austin

# Or all 12 in-scope dry races (resumable, ~2.1s/request, ~90 min total):
.\.venv\Scripts\python.exe webapp\pipeline\fetch_replay.py build-all 2024_bahrain 2023_monza 2023_abudhabi 2024_spain 2023_singapore 2023_japan 2023_austria 2024_imola 2025_austin 2023_hungary 2025_brazil 2024_austin
```

### What the numbers mean & honest limitations

- **What the numbers mean:** Every strategy result is a **model projection relative to the real strategy** (`time_delta = sim_chosen - sim_real`, `projected_finish = real_finish + time_delta`), not a prediction of what would have happened in reality.
- **Rivals don't react:** Rivals replay their real telemetry and real finish times; traffic and overtaking are not modelled (your car may appear to pass through slower cars).
- **Safety cars:** The replay uses the real safety car and VSC timings from the race.
- **Scope & validation:** The race picker shows the **10 replay-ready dry races** (wet, red-flag, and gate-failing races are excluded from the UI). The model was validated on unseen races at decision laps **25 and 35** only.
- **Replay quality gates & clock shifts:**
  - **Original gate (strict, worst-of-15-laps):** required median <= 100 and worst <= 200 across a 15-lap sample including pit-in/out laps; 5 races passed (`2024_bahrain`, `2024_spain`, `2024_imola`, `2025_austin`, `2024_austin`).
  - **Gate v2 (current rule, defined after seeing diagnostics):** on normal (non-pit-in/out) laps, requires `median <= 60` and `p95 <= 250` track units, alongside coverage (`finisher max gap <= 5s`), zero result mismatches, and size (`<= 6 MB`). **10 of 12 races pass** (`2023_singapore` and `2023_hungary` fail `normal median <= 60` and remain `replay_ready=false`). No constant per-race clock shifts were applied (`applied_shifts_ms: {}` in `data/processed/replay/clock_shifts.json`).

### End-to-end smoke test

With the server running on `http://127.0.0.1:8000`:

```powershell
Set-Location webapp\ui; npm.cmd run test:e2e
```

### Credits

- **Background music (optional, user-supplied):** Place a royalty-free track (under 3 MB) at `webapp/ui/public/audio/theme.mp3`. If the file is missing, sound controls are hidden automatically.
  - Track title: _[fill in]_
  - Author: _[fill in]_
  - Source: _[fill in]_
  - Licence: _[fill in]_
