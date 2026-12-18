"""Modèle de prévision : ARIMA saisonnier (statsmodels) sur la consommation journalière."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA


def parse_order(s: str, size: int) -> tuple:
    order = tuple(int(v) for v in s.split(","))
    if len(order) != size:
        raise ValueError(f"{size} entiers attendus, reçu {s!r}")
    return order


def fit(y_train: pd.Series, order: tuple, seasonal: tuple):
    return ARIMA(y_train, order=order, seasonal_order=seasonal).fit()


def forecast(res, y: pd.Series, horizon: int) -> pd.Series:
    """Prévoit `horizon` jours après la fin de `y`, à paramètres figés.

    `apply` rejoue le modèle ajusté (sans refit) sur `y` : un ancien modèle et un nouveau
    prévoient ainsi à partir des mêmes observations et se comparent à armes égales.
    """
    return res.apply(y).forecast(horizon)


def metrics(y_true: pd.Series, y_pred: pd.Series) -> dict:
    err = np.asarray(y_true) - np.asarray(y_pred)
    return {"mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err ** 2))),
            "mape": float(np.mean(np.abs(err / np.asarray(y_true))) * 100)}


def plot(y_train: pd.Series, y_test: pd.Series, y_pred: pd.Series):
    fig, ax = plt.subplots(figsize=(10, 4))
    y_train.iloc[-120:].plot(ax=ax, label="entraînement")
    y_test.plot(ax=ax, label="réel")
    y_pred.plot(ax=ax, label="prévision", linestyle="--")
    ax.set_ylabel(y_test.name)
    ax.legend()
    return fig


def plot_residuals(y_test: pd.Series, y_pred: pd.Series):
    """Erreurs de prévision jour par jour : un biais (toutes du même signe) se voit tout de suite."""
    err = y_test - y_pred
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 3.5))
    err.plot(ax=ax1, marker="o")
    ax1.axhline(0, color="grey", linewidth=1)
    ax1.set_title("résidus (réel − prévision)")
    ax2.hist(err, bins=15)
    ax2.set_title("distribution des résidus")
    fig.tight_layout()
    return fig
