"""Données de consommation électrique : téléchargement, génération, découpage, dérive simulée, contrôles.

Source par défaut : pic journalier de consommation brute d'électricité en France (RTE, diffusé par
ODRÉ sous Licence Ouverte 2.0), en GW, avec la température moyenne nationale. Série synthétique de même
forme si le téléchargement est impossible.

Cycle de vie (un bucket S3 par étape) :

    raw/energy.csv ──► dataset/energy_dataset.csv ──► preprocessed/preprocessed_energy.csv
    série complète     ce qui est "connu" à date       série journalière validée
                       (40 % au départ, + N jours à chaque enrichissement)
"""
from pathlib import Path

import numpy as np
import pandas as pd

DATE_COL, TARGET = "date", "consumption"  # à adapter au vrai jeu de données
FREQ = "D"          # les données horaires sont moyennées par jour : un fit ARIMA reste rapide
INITIAL_SHARE = 0.4 # part de la série brute dans le dataset initial ; le reste est révélé par l'enrichissement
N_NEW = 60          # jours ajoutés à chaque enrichissement
N_TEST = 30         # derniers jours réservés à l'évaluation
MIN_DAYS = 2 * 365

RAW_FILE = "raw/energy.csv"
DATASET_FILE = "dataset/energy_dataset.csv"
PREPROCESSED_FILE = "preprocessed/preprocessed_energy.csv"

DRIFT_KINDS = ["none", "level", "trend", "noise", "heatwave"]

RTE_URL = ("https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
           "pic-journalier-consommation-brute/exports/csv?delimiter=%2C")


def read_csv(path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=[DATE_COL], index_col=DATE_COL).sort_index()
    if TARGET not in df.columns:
        raise ValueError(f"colonne '{TARGET}' absente de {path} (colonnes : {list(df.columns)})")
    return df


def write_csv(df: pd.DataFrame, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index_label=DATE_COL)


def rte_peak(url: str = RTE_URL, years: int | None = None) -> pd.DataFrame:
    """Pic journalier de consommation (GW) et température moyenne (°C) depuis 2012, ou sur `years` ans."""
    src = pd.read_csv(url, parse_dates=["date"], encoding="utf-8-sig")
    df = pd.DataFrame({TARGET: (src["pic_journalier_consommation"] / 1000).round(3).to_numpy(),
                       "temperature": src["temperature_moyenne"].to_numpy()},
                      index=pd.DatetimeIndex(src["date"], name=DATE_COL)).sort_index()
    return df if years is None else df[df.index > df.index.max() - pd.DateOffset(years=years)]


def synthetic(days: int = 6 * 365, seed: int = 42) -> pd.DataFrame:
    """Pic journalier synthétique (GW, ordre de grandeur français) : tendance, saisonnalités, effet température."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2022-01-01", periods=days, freq=FREQ, name=DATE_COL)
    t = np.arange(days)
    temp = 12 + 9 * np.sin(2 * np.pi * (t - 110) / 365.25) + rng.normal(0, 2, days)
    y = (60 + 0.003 * t                           # croissance lente
         - 3.6 * (idx.dayofweek >= 5)             # baisse le week-end
         - 0.48 * (temp - 12)                     # chauffage quand il fait froid
         + rng.normal(0, 0.9, days))
    return pd.DataFrame({TARGET: y.round(3), "temperature": temp.round(1)}, index=idx)


def original_dataset(raw: pd.DataFrame, share: float = INITIAL_SHARE) -> pd.DataFrame:
    """Historique initial : les premiers jours de la série, `share` de sa durée (jours entiers)."""
    days = raw.index.normalize()
    end = days.min() + (days.max() - days.min()) * share
    return raw[days <= end.normalize()]


def next_batch(raw: pd.DataFrame, dataset: pd.DataFrame, n_days: int = N_NEW) -> pd.DataFrame:
    """Les `n_days` jours de `raw` qui suivent la dernière date de `dataset`."""
    last = dataset.index.max()
    end = last.normalize() + pd.Timedelta(days=n_days + 1)
    return raw[(raw.index > last) & (raw.index < end)]


def temperature_sensitivity(df: pd.DataFrame) -> float:
    """Variation de la consommation par degré (pente de la régression linéaire, négative : chauffage)."""
    return float(np.polyfit(df["temperature"], df[TARGET], 1)[0])


def drift(batch: pd.DataFrame, kind: str, magnitude: float, seed: int = 0,
          sensitivity: float | None = None) -> pd.DataFrame:
    """Copie de `batch` avec une dérive simulée, relative à la moyenne / l'écart-type de la cible.

    `sensitivity` (consommation par degré) règle la canicule ; par défaut, estimée sur `batch`.
    """
    if kind not in DRIFT_KINDS:
        raise ValueError(f"dérive inconnue : {kind!r}")
    out, y = batch.copy(), batch[TARGET]
    n, rng = len(y), np.random.default_rng(seed)
    if kind == "level":        # saut brutal : nouveau gros client industriel
        out[TARGET] = y + magnitude * y.mean()
    elif kind == "trend":      # évolution progressive : électrification du chauffage
        out[TARGET] = y + np.linspace(0, magnitude * y.mean(), n)
    elif kind == "noise":      # compteurs ou comportements plus bruités
        out[TARGET] = y + rng.normal(0, magnitude * 5 * y.std(), n)
    elif kind == "heatwave":   # dérive de covariable : la température monte, la conso suit
        if "temperature" not in batch.columns:
            raise ValueError("la dérive 'heatwave' demande une colonne 'temperature'")
        if sensitivity is None:
            sensitivity = temperature_sensitivity(batch)
        out["temperature"] = batch["temperature"] + magnitude * 50       # +10 °C pour 0.2
        out[TARGET] = y + sensitivity * magnitude * 50
    return out.round(3)


def to_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Série journalière régulière : moyenne par jour, trous interpolés."""
    return df.select_dtypes("number").resample(FREQ).mean().interpolate()


def validate(df: pd.DataFrame) -> dict:
    """Contrat de données avant entraînement."""
    checks = {"rows": len(df) >= MIN_DAYS, "no_nan": not df.isna().any().any(),
              "daily_index": df.index.freq == FREQ, "positive_target": bool((df[TARGET] > 0).all())}
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        raise ValueError(f"contrôles de données en échec : {failed} ({len(df)} jours)")
    return {"rows": len(df), "start": str(df.index[0].date()), "end": str(df.index[-1].date())}


def train_test(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    y = df[TARGET].asfreq(FREQ)
    return y.iloc[:-N_TEST], y.iloc[-N_TEST:]
