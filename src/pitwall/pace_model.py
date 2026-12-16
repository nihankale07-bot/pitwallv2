"""Frozen pace model: lap time = driver level + slope*lap + wear*tyre_age + compound offset,
fitted by ridge (lambda=30) toward priors taken from other races."""
import json

import numpy as np
import pandas as pd

from pitwall.clean import PROCESSED_DIR
from pitwall.pace import fit_race

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]
LAM = 30
MIN_LAPS_PER_DRIVER = 8
PRIORS_PATH = PROCESSED_DIR / "pace_priors.json"


PAIRS = [("MEDIUM", "SOFT"), ("HARD", "MEDIUM"), ("HARD", "SOFT")]


def priors_from_races(df: pd.DataFrame, races):
    """Slope and per-compound wear: median of per-race free fits over `races`."""
    fits = [fit_race(df[df["race"] == r]) for r in races]
    slope = float(np.median([f["lap_slope"] for f in fits]))
    wear = {}
    for c in COMPOUNDS:
        vals = [f[f"wear_{c}"] for f in fits if f"wear_{c}" in f]
        wear[c] = float(np.median(vals)) if vals else np.nan
    fallback = float(np.nanmedian(list(wear.values())))
    wear = {c: (w if not np.isnan(w) else fallback) for c, w in wear.items()}
    return slope, wear


def offsets_from_races(df: pd.DataFrame, races, min_races: int = 3, min_agree: float = 0.75) -> dict:
    """Borrowed compound pace offsets from `races`.

    For each pair (A, B), borrows the median gap if at least `min_races`
    contain the pair and at least `min_agree` agree on sign; otherwise 0.
    Solves for per-compound offsets (least squares, SOFT=0) from the gaps.
    """
    race_offs = []
    for r in races:
        fit = fit_race(df[df["race"] == r])
        off = {fit["ref"]: 0.0}
        off.update({k.split("_")[1]: v for k, v in fit.items() if k.startswith("offset_")})
        race_offs.append(off)

    gaps = {}
    for a, b in PAIRS:
        vals = [o[a] - o[b] for o in race_offs if a in o and b in o]
        if len(vals) >= min_races:
            pos = sum(v > 0 for v in vals)
            neg = sum(v < 0 for v in vals)
            if max(pos, neg) / len(vals) >= min_agree:
                gaps[(a, b)] = float(np.median(vals))
                continue
        gaps[(a, b)] = 0.0

    # Least-squares fit of per-compound offsets to the 3 pairwise gaps (SOFT=0)
    idx = {c: i for i, c in enumerate(COMPOUNDS)}
    A = np.zeros((len(PAIRS) + 1, len(COMPOUNDS)))
    b_vec = np.zeros(len(PAIRS) + 1)
    for row_i, (a, b) in enumerate(PAIRS):
        A[row_i, idx[a]] = 1.0
        A[row_i, idx[b]] = -1.0
        b_vec[row_i] = gaps[(a, b)]
    A[len(PAIRS), idx["SOFT"]] = 1.0
    b_vec[len(PAIRS)] = 0.0
    sol, *_ = np.linalg.lstsq(A, b_vec, rcond=None)
    return {c: float(sol[idx[c]]) for c in COMPOUNDS}


def save_priors(slope, wear, races, path=PRIORS_PATH):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"slope": slope, "wear": wear, "lam": LAM, "races": list(races)}, f, indent=2)


class PaceModel:
    def __init__(self, slope: float, wear: dict, lam: float = LAM, offset: dict | None = None):
        self.slope, self.wear, self.lam = slope, wear, lam
        self.offset = offset or {}
        self.drivers = None
        self.comps = None

    @classmethod
    def from_file(cls, path=PRIORS_PATH):
        with open(path, "r", encoding="utf-8") as f:
            p = json.load(f)
        return cls(p["slope"], p["wear"], p.get("lam", LAM))

    # ---- internals ----
    def _prior(self, lap, tyre_age, compound):
        w = pd.Series(compound).map(self.wear).to_numpy(float)
        o = pd.Series(compound).map(self.offset).to_numpy(float) if self.offset else 0.0
        return self.slope * lap + w * tyre_age + o

    def _parts(self, driver, lap, tyre_age, compound):
        D = np.column_stack([(driver == k).astype(float) for k in self.drivers])
        cols = [lap]
        for c in self.comps:                                   # wear: tyre age on that compound only
            cols.append(np.where(compound == c, tyre_age, 0.0))
        for c in self.comps[1:]:                               # compound offsets
            cols.append((compound == c).astype(float))
        return D, np.column_stack(cols)

    # ---- public ----
    def fit(self, train: pd.DataFrame):
        """Fit on clean dry laps seen so far (columns: driver_number, lap_number,
        tyre_age, compound, lap_duration)."""
        counts = train["driver_number"].value_counts()
        self.drivers = sorted(counts[counts >= MIN_LAPS_PER_DRIVER].index)
        train = train[train["driver_number"].isin(self.drivers)]
        self.comps = train["compound"].value_counts().index.tolist()

        drv = train["driver_number"].to_numpy()
        lap = train["lap_number"].to_numpy(float)
        age = train["tyre_age"].to_numpy(float)
        comp = train["compound"].to_numpy()

        D, P = self._parts(drv, lap, age, comp)
        self.scale = np.sqrt((P ** 2).mean(axis=0))
        self.scale[self.scale == 0] = 1.0
        X = np.hstack([D, P / self.scale])
        y = train["lap_duration"].to_numpy(float) - self._prior(lap, age, comp)

        pen = np.concatenate([np.zeros(D.shape[1]), np.full(P.shape[1], np.sqrt(self.lam))])
        Xa = np.vstack([X, np.diag(pen)])                      # ridge as extra rows
        ya = np.concatenate([y, np.zeros(len(pen))])
        self.beta, *_ = np.linalg.lstsq(Xa, ya, rcond=None)
        return self

    def predict(self, driver_number, lap_number, tyre_age, compound) -> np.ndarray:
        """Predicted lap time(s). NaN for a driver or compound not seen in the fit."""
        drv = np.atleast_1d(np.asarray(driver_number))
        lap = np.atleast_1d(np.asarray(lap_number, dtype=float))
        age = np.atleast_1d(np.asarray(tyre_age, dtype=float))
        comp = np.atleast_1d(np.asarray(compound))
        D, P = self._parts(drv, lap, age, comp)
        pred = np.hstack([D, P / self.scale]) @ self.beta + self._prior(lap, age, comp)
        known = np.isin(drv, self.drivers) & np.isin(comp, self.comps)
        return np.where(known, pred, np.nan)