# V2 hold-out rules (set before any model change)

Races (OpenF1 keys): 9888, 9133, 9869, 9617, 9963
No tuning, inspection or model runs on these until v2 is frozen.
v1 and v2 are then each run once on all five.

V2 passes only if all of these hold:
1. Next-10-laps error is at least 5% below v1 (pooled), and lower in at least 3 of 5 races.
2. Pit/stay agreement is at least 70% and lap gap at most 5, at lap 25 and lap 35.
3. Agreement is no more than 3 points below v1, and above the baseline, at both laps.
