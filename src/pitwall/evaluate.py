"""Walk-forward test of the frozen pace model (ridge, lambda=30), on the
development races and, separately, on the untouched hold-out races."""
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.ingest import load_race_config
from pitwall.pace import fit_race

CUTOFFS = [15, 25, 35, 45]
HORIZON = 10
MIN_LAPS_PER_DRIVER = 8
SKIP_RACES = {"2024_brazil", "2024_britain"}   # no clean laps / too few
COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]
LAM = 30                                       # frozen


def _prior_from(fits, exclude=None):
    """Slope and per-compound wear: median over the development fits (minus `exclude`)."""
    others = [f for r, f in fits.items() if r != exclude]
    slope = float(np.median([f["lap_slope"] for f in others]))
    wear = {}
    for c in COMPOUNDS:
        vals = [f[f"wear_{c}"] for f in others if f"wear_{c}" in f]
        wear[c] = float(np.median(vals)) if vals else np.nan
    fallback = np.nanmedian(list(wear.values()))
    return slope, {c: (w if not np.isnan(w) else float(fallback)) for c, w in wear.items()}


def _prior_part(d, slope, wear):
    w = d["compound"].map(wear).to_numpy(float)
    return slope * d["lap_number"].to_numpy(float) + w * d["tyre_age"].to_numpy(float)


def _ridge_predict(train, test, slope, wear, lam):
    """Driver levels (unpenalised) + penalised deviations from the prior."""
    counts = train["driver_number"].value_counts()
    drivers = sorted(counts[counts >= MIN_LAPS_PER_DRIVER].index)
    train = train[train["driver_number"].isin(drivers)]
    comps = train["compound"].value_counts().index.tolist()
    test = test[test["driver_number"].isin(drivers) & test["compound"].isin(comps)]
    if len(train) == 0 or len(test) == 0:
        return pd.Series(dtype=float)

    def parts(d):
        D = np.column_stack([(d["driver_number"] == k).to_numpy(float) for k in drivers])
        cols = [d["lap_number"].to_numpy(float)]
        for c in comps:                                   # wear: tyre age on that compound only
            cols.append(np.where(d["compound"] == c, d["tyre_age"], 0.0))
        for c in comps[1:]:                               # compound offsets
            cols.append((d["compound"] == c).to_numpy(float))
        return D, np.column_stack(cols)

    D, P = parts(train)
    scale = np.sqrt((P ** 2).mean(axis=0))
    scale[scale == 0] = 1.0
    X = np.hstack([D, P / scale])
    y = train["lap_duration"].to_numpy(float) - _prior_part(train, slope, wear)

    pen = np.concatenate([np.zeros(D.shape[1]), np.full(P.shape[1], np.sqrt(lam))])
    Xa = np.vstack([X, np.diag(pen)])
    ya = np.concatenate([y, np.zeros(len(pen))])
    beta, *_ = np.linalg.lstsq(Xa, ya, rcond=None)

    Dt, Pt = parts(test)
    pred = np.hstack([Dt, Pt / scale]) @ beta + _prior_part(test, slope, wear)
    return pd.Series(pred, index=test.index)


def _naive(train, test):
    last5 = (train.sort_values("lap_number").groupby("driver_number")["lap_duration"]
             .apply(lambda s: s.tail(5).median()))
    return test["driver_number"].map(last5).dropna()


def _load():
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    return df[df["is_clean_dry_lap"]].dropna(subset=["lap_duration", "tyre_age", "compound"])


def _split():
    cfg = load_race_config()
    dev = [r["label"] for r in cfg if not r.get("holdout") and r["label"] not in SKIP_RACES]
    hold = [r["label"] for r in cfg if r.get("holdout")]
    return dev, hold


def _score_race(d, race, slope, wear):
    rows = []
    for K in CUTOFFS:
        train = d[d["lap_number"] <= K]
        test = d[(d["lap_number"] > K) & (d["lap_number"] <= K + HORIZON)]
        if len(test) < 20:
            continue
        preds = pd.DataFrame({
            "naive": _naive(train, test),
            "r30": _ridge_predict(train, test, slope, wear, LAM),
        }).dropna()
        if preds.empty:
            continue
        actual = test.loc[preds.index, "lap_duration"]
        err = preds.sub(actual, axis=0).abs().mean().round(3)
        rows.append({"race": race, "K": K, "n": len(preds), **err.to_dict()})
    return rows


def evaluate_dev() -> pd.DataFrame:
    """Development races; each race's prior comes from the OTHER development races."""
    df = _load()
    dev, _ = _split()
    fits = {r: fit_race(df[df["race"] == r]) for r in dev}
    rows = []
    for race in dev:
        slope, wear = _prior_from(fits, exclude=race)
        rows += _score_race(df[df["race"] == race], race, slope, wear)
    return pd.DataFrame(rows)


def evaluate_holdout() -> pd.DataFrame:
    """Hold-out races; the prior comes from ALL development races, never from hold-out ones."""
    df = _load()
    dev, hold = _split()
    fits = {r: fit_race(df[df["race"] == r]) for r in dev}
    slope, wear = _prior_from(fits)
    rows = []
    for race in hold:
        rows += _score_race(df[df["race"] == race], race, slope, wear)
    return pd.DataFrame(rows)