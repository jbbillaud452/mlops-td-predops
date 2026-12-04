"""Energy-consumption data: load it, split it, and simulate a new (possibly drifted) batch.

Timeline used everywhere in the lab:

    |------------------- history -------------------|---- incoming (N_NEW days) ----|
    what we had at first training time               "production" data that arrives later,
                                                     optionally with simulated drift

`current()` = history + incoming (if it arrived). Training always uses `current()`
and keeps its last N_TEST days as test set, so the same code serves P1 and the CT loop.
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CSV = Path(os.getenv("ENERGY_CSV", DATA / "energy.csv"))
INCOMING = DATA / "incoming.csv"
DATE_COL, TARGET = "date", "consumption"  # adapt these two names to the real dataset
FREQ = "D"  # hourly data is averaged per day: keeps ARIMA fits in seconds
N_NEW, N_TEST = 60, 30


def synthetic(days: int = 3 * 365, seed: int = 42) -> pd.DataFrame:
    """Daily consumption (MWh) with trend, yearly + weekly seasonality and a temperature effect."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2022-01-01", periods=days, freq=FREQ, name=DATE_COL)
    t = np.arange(days)
    temp = 12 + 9 * np.sin(2 * np.pi * (t - 110) / 365.25) + rng.normal(0, 2, days)
    y = (1000 + 0.05 * t                          # slow growth
         - 60 * (idx.dayofweek >= 5)              # weekend drop
         - 8 * (temp - 12)                        # heating when cold
         + rng.normal(0, 15, days))
    return pd.DataFrame({TARGET: y.round(1), "temperature": temp.round(1)}, index=idx)


def load() -> pd.DataFrame:
    """The full raw series (real CSV if present, synthetic otherwise), regular daily index."""
    if not CSV.exists():
        return synthetic()
    df = pd.read_csv(CSV, parse_dates=[DATE_COL], index_col=DATE_COL).sort_index()
    return df.select_dtypes("number").resample(FREQ).mean().interpolate()


def history() -> pd.DataFrame:
    return load().iloc[:-N_NEW]


def incoming() -> pd.DataFrame | None:
    if not INCOMING.exists():
        return None
    return pd.read_csv(INCOMING, parse_dates=[DATE_COL], index_col=DATE_COL).asfreq(FREQ)


def current() -> pd.DataFrame:
    new = incoming()
    return history() if new is None else pd.concat([history(), new]).asfreq(FREQ)


def drift(batch: pd.DataFrame, kind: str, magnitude: float, seed: int = 0) -> pd.DataFrame:
    """Return a drifted copy of `batch`. magnitude is relative to the target's mean / std."""
    out, y = batch.copy(), batch[TARGET]
    n, rng = len(y), np.random.default_rng(seed)
    if kind == "level":        # sudden shift: new big industrial customer
        out[TARGET] = y + magnitude * y.mean()
    elif kind == "trend":      # gradual change: electrification of heating
        out[TARGET] = y + np.linspace(0, magnitude * y.mean(), n)
    elif kind == "noise":      # noisier meters / behaviour
        out[TARGET] = y + rng.normal(0, magnitude * 5 * y.std(), n)
    elif kind == "heatwave":   # covariate drift: temperature rises, consumption follows
        out["temperature"] = batch["temperature"] + magnitude * 50
        out[TARGET] = y - 8 * magnitude * 50
    elif kind != "none":
        raise ValueError(f"unknown drift kind {kind!r}")
    return out.round(1)


def simulate_incoming(kind: str = "none", magnitude: float = 0.2) -> pd.DataFrame:
    """Write the next N_NEW days ("production data") to data/incoming.csv, drifted or not."""
    batch = drift(load().iloc[-N_NEW:], kind, magnitude)
    DATA.mkdir(exist_ok=True)
    batch.to_csv(INCOMING)
    return batch


def train_test(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    y = df[TARGET]
    return y.iloc[:-N_TEST], y.iloc[-N_TEST:]


def validate(df: pd.DataFrame) -> dict:
    """Minimal data contract before training: enough rows, no gaps, no NaN, positive target."""
    checks = {"rows": len(df) >= 2 * 365, "no_nan": not df.isna().any().any(),
              "daily_index": df.index.freq == FREQ, "positive_target": bool((df[TARGET] > 0).all())}
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        raise ValueError(f"data checks failed: {failed}")
    return {"rows": len(df), "start": str(df.index[0].date()), "end": str(df.index[-1].date())}


if __name__ == "__main__":
    from src.tracer import trace

    with trace("check_data"):
        print(validate(current()))
