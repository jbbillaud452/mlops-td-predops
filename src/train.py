"""P1 — fit an ARIMA model on the energy series, track and register it in MLflow.

    python -m src.train --order 1,1,1
    python -m src.train --order 2,1,2 --seasonal 1,0,1,7
"""
import argparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from statsmodels.tsa.arima.model import ARIMA

from src import data
from src.tracer import trace

EXPERIMENT, MODEL_NAME = "energy-forecast", "energy_arima"


def fit(y_train: pd.Series, order: tuple, seasonal: tuple):
    return ARIMA(y_train, order=order, seasonal_order=seasonal).fit()


def forecast(res, y: pd.Series, horizon: int) -> pd.Series:
    """Forecast `horizon` steps after the end of `y`, with the model's fixed parameters.

    `apply` re-runs the fitted model (no refit) on `y`, so an old champion and a fresh
    challenger forecast from the same observations and are compared on equal footing.
    """
    return res.apply(y).forecast(horizon)


def load(ref: str = "@champion"):
    """Fitted ARIMA from the registry ('@alias' or a version number), None if it does not exist."""
    uri = f"models:/{MODEL_NAME}{ref}" if ref.startswith("@") else f"models:/{MODEL_NAME}/{ref}"
    try:
        return mlflow.statsmodels.load_model(uri)
    except mlflow.exceptions.MlflowException:
        return None


def metrics(y_true: pd.Series, y_pred: pd.Series) -> dict:
    err = y_true.values - y_pred.values
    return {"mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err ** 2))),
            "mape": float(np.mean(np.abs(err / y_true.values)) * 100)}


def plot(y_train: pd.Series, y_test: pd.Series, y_pred: pd.Series):
    fig, ax = plt.subplots(figsize=(10, 4))
    y_train.iloc[-120:].plot(ax=ax, label="train")
    y_test.plot(ax=ax, label="actual")
    y_pred.plot(ax=ax, label="forecast", linestyle="--")
    ax.set_ylabel(data.TARGET)
    ax.legend()
    return fig


def train(order: tuple, seasonal: tuple) -> dict:
    y_train, y_test = data.train_test(data.current())
    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"arima{order}x{seasonal}") as run:
        mlflow.log_params({"order": order, "seasonal_order": seasonal, "n_train": len(y_train),
                           "train_end": str(y_train.index[-1].date())})
        res = fit(y_train, order, seasonal)
        y_pred = forecast(res, y_train, len(y_test))
        scores = metrics(y_test, y_pred)
        mlflow.log_metrics(scores | {"aic": res.aic})
        mlflow.log_figure(plot(y_train, y_test, y_pred), "forecast.png")
        info = mlflow.statsmodels.log_model(res, name="model", registered_model_name=MODEL_NAME)
        print(f"run {run.info.run_id}: {scores} -> {MODEL_NAME} v{info.registered_model_version}")
    bootstrap_champion(info.registered_model_version)
    return scores | {"version": info.registered_model_version}


def bootstrap_champion(version) -> None:
    """The very first model becomes champion; afterwards only promote.py moves the alias."""
    client = MlflowClient()
    if "champion" not in client.get_registered_model(MODEL_NAME).aliases:
        client.set_registered_model_alias(MODEL_NAME, "champion", version)
        print(f"no champion yet: v{version} is now @champion")


def parse(s: str) -> tuple:
    return tuple(int(v) for v in s.split(","))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--order", default="1,1,1", help="p,d,q")
    p.add_argument("--seasonal", default="0,0,0,0", help="P,D,Q,s (s=7: weekly cycle)")
    a = p.parse_args()
    with trace("train"):
        train(parse(a.order), parse(a.seasonal))
