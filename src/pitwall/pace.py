"""Per-race lap-time model: driver level + lap slope (fuel + track evolution)
+ tyre wear rate per compound + compound offsets, plus optional extra columns
(e.g. traffic). Estimation only."""
import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR

MIN_LAPS_PER_DRIVER = 10


def fit_race(d: pd.DataFrame, extra_cols=None, return_resid=False):
    extra_cols = extra_cols or []
    d = d.dropna(subset=["lap_duration", "tyre_age", "compound"]).copy()
    counts = d["driver_number"].value_counts()
    d = d[d["driver_number"].isin(counts[counts >= MIN_LAPS_PER_DRIVER].index)]

    comps = d["compound"].value_counts().index.tolist()  # most-used first
    ref = comps[0]                                       # reference compound

    drv = pd.get_dummies(d["driver_number"], prefix="drv", dtype=float)
    parts, names = [drv.to_numpy()], list(drv.columns)

    parts.append(d[["lap_number"]].to_numpy(float))
    names.append("lap_slope")

    for c in comps:  # tyre wear: tyre age counts only on that compound's laps
        parts.append(np.where(d["compound"] == c, d["tyre_age"], 0.0)[:, None])
        names.append(f"wear_{c}")

    for c in comps[1:]:  # compound offsets relative to the reference compound
        parts.append((d["compound"] == c).to_numpy(float)[:, None])
        names.append(f"offset_{c}_vs_{ref}")

    for col in extra_cols:  # extra regressors, e.g. traffic buckets
        parts.append(d[[col]].to_numpy(float))
        names.append(f"x_{col}")

    X = np.hstack(parts)
    y = d["lap_duration"].to_numpy(float)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta

    rank = int(np.linalg.matrix_rank(X))
    s2 = float(resid @ resid) / max(len(y) - rank, 1)
    se = np.sqrt(np.diag(np.linalg.pinv(X.T @ X)) * s2)

    out = {
        "n_laps": len(d),
        "n_drivers": drv.shape[1],
        "rank_ok": bool(rank == X.shape[1]),
        "raw_std": float(y.std()),
        "rmse": float(np.sqrt(np.mean(resid ** 2))),
        "ref": ref,
    }
    for n, b, s in zip(names, beta, se):
        if not n.startswith("drv_"):
            out[n] = float(b)
            if n.startswith("x_"):
                out[f"se_{n}"] = float(s)
    if return_resid:
        return out, pd.Series(resid, index=d.index)
    return out


def fit_all() -> pd.DataFrame:
    df = pd.read_parquet(PROCESSED_DIR / "laps_model_ready.parquet")
    df = df[df["is_clean_dry_lap"]]
    rows = []
    for race, d in df.groupby("race"):
        r = fit_race(d)
        r["race"] = race
        rows.append(r)
    return pd.DataFrame(rows).set_index("race").round(3)