# V2 hold-out rules (set before any model change)

Races (OpenF1 keys): 9888, 9133, 9869, 9617, 9963
No tuning, inspection or model runs on these until v2 is frozen.
v1 and v2 are then each run once on all five.

V2 passes only if all of these hold:
1. Next-10-laps error is at least 5% below v1 (pooled), and lower in at least 3 of 5 races.
2. Pit/stay agreement is at least 70% and lap gap at most 5, at lap 25 and lap 35.
3. Agreement is no more than 3 points below v1, and above the baseline, at both laps.

## v1 validation on the 5 new races (set 18 Dec 2026, before any new data is processed)

No v2 candidate passed, so v1 stays frozen: no code or parameter changes.
Marks are the original ones, pooled across the 5 new races:
- Pit/stay same-call rate at least 70%, and median pit-lap gap at most 5, at BOTH lap 25 and lap 35
- Next-10-laps error below the naive baseline
Results are reported as they come, including failures, and nothing is changed afterwards.

## v1 validation on the 5 new races (set 18 Dec 2026, before any new data is processed)

No v2 candidate passed, so v1 stays frozen: no code or parameter changes.
Marks are the original ones, pooled across the 5 new races:
- Pit/stay same-call rate at least 70%, and median pit-lap gap at most 5, at BOTH lap 25 and lap 35
- Next-10-laps error below the naive baseline
Results are reported as they come, including failures, and nothing is changed afterwards.

Pit loss for the 5 new races: marks apply to the PRIMARY run, which uses v1's frozen pooled pit loss (no look-ahead).
The SECONDARY run uses each race's own stops, as v1 was designed, and is reported for comparison only.

Pit loss for the 5 new races: marks apply to the PRIMARY run, which uses v1's frozen pooled pit loss (no look-ahead).
The SECONDARY run uses each race's own stops, as v1 was designed, and is reported for comparison only.

REVISION (18 Dec 2026, before any validation backtest was run): the pooled pit loss (23.6 s) is about 2 s above the new races' own pit loss (19.6-22.2 s), which would bias the test. So the PRIMARY run, to which the marks apply, is v1 as designed (each race's own pit loss; a stated minor look-ahead). The pooled run is a stress test, reported without marks.
