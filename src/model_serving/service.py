"""API de prévision de consommation électrique (BentoML).

    curl -X POST localhost:8002/predict -H 'Content-Type: application/json' -d '{"horizon": 7}'
"""
import json
from pathlib import Path
from typing import Annotated

import bentoml
from annotated_types import Ge, Le
from fastapi import FastAPI
from prometheus_client import Counter, Gauge, Histogram
from statsmodels.tsa.arima.model import ARIMAResults

HERE = Path(__file__).resolve().parent
MODEL_TAG = (HERE / "bento_model_tag.txt").read_text().strip()

api = FastAPI()

forecast_requests_total = Counter(
    "energy_forecast_requests_total", "Nombre de prévisions effectuées")
forecast_horizon_hist = Histogram(
    "energy_forecast_horizon_days", "Horizons demandés (jours)", buckets=[1, 3, 7, 14, 30, 60, 90, 180, 365])
forecast_mean_gauge = Gauge(
    "energy_forecast_mean", "Consommation moyenne de la dernière prévision", multiprocess_mode="mostrecent")
forecast_uncertainty_gauge = Gauge(
    "energy_forecast_relative_uncertainty",
    "Demi-largeur moyenne de l'intervalle à 95 % / prévision moyenne", multiprocess_mode="mostrecent")


def load_metrics() -> dict:
    return json.loads((HERE / "metrics_energy.json").read_text())


@api.get("/metadata")
def metadata() -> dict:
    ref = bentoml.models.get(MODEL_TAG)
    md = ref.info.metadata
    return {"status": "ok", "service": "EnergyForecaster", "bento_model_tag": str(ref.tag),
            "model_name": ref.tag.name, "model_version": ref.tag.version,
            "mlflow_run_id": md.get("mlflow.run_id"), "model_uri": md.get("mlflow.model_uri"),
            "order": md.get("order"), "seasonal": md.get("seasonal"), "data_end": md.get("data_end")}


@api.get("/model_perf")
def model_perf() -> dict:
    return load_metrics()


@bentoml.service(workers=1, traffic={"timeout": 30})
@bentoml.asgi_app(api)
class EnergyForecaster:
    model_ref = bentoml.models.BentoModel(MODEL_TAG)

    def __init__(self):
        self.model = ARIMAResults.load(self.model_ref.path_of("model.pkl"))

    @bentoml.api
    def predict(self, horizon: Annotated[int, Ge(1), Le(365)] = 7) -> dict:
        pred = self.model.get_forecast(horizon)
        mean, ci = pred.predicted_mean, pred.conf_int(alpha=0.05)
        lower, upper = ci.iloc[:, 0], ci.iloc[:, 1]

        forecast_requests_total.inc()
        forecast_horizon_hist.observe(horizon)
        forecast_mean_gauge.set(float(mean.mean()))
        forecast_uncertainty_gauge.set(float(((upper - lower) / 2).mean() / mean.mean()))

        return {"horizon": horizon, "model": MODEL_TAG,
                "dates": [str(d.date()) for d in mean.index],
                "forecast": mean.round(3).tolist(),  # GW, au MW près
                "lower_95": lower.round(3).tolist(), "upper_95": upper.round(3).tolist()}
