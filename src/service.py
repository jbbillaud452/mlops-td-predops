"""BentoML service serving the production ARIMA (latest model in the BentoML store).

    bentoml serve src.service:EnergyForecaster --port 3000
    curl -X POST localhost:3000/forecast -H 'Content-Type: application/json' -d '{"horizon": 7}'
"""
import bentoml
from statsmodels.tsa.arima.model import ARIMAResults

MODEL_NAME = "energy_arima"


@bentoml.service(workers=1)  # one worker, so /reload swaps the model everyone uses
class EnergyForecaster:
    def __init__(self):
        self.model, self.tag = None, None
        self.reload()

    @bentoml.api
    def reload(self) -> dict:
        try:
            ref = bentoml.models.get(f"{MODEL_NAME}:latest")
        except bentoml.exceptions.NotFound:
            return {"model": None, "detail": "no model yet: run `python -m src.promote`"}
        self.model, self.tag = ARIMAResults.load(ref.path_of("model.pkl")), str(ref.tag)
        return {"model": self.tag, "labels": ref.info.labels}

    @bentoml.api
    def forecast(self, horizon: int = 7) -> dict:
        if self.model is None:
            raise bentoml.exceptions.ServiceUnavailable("no model loaded yet")
        pred = self.model.forecast(horizon)
        return {"model": self.tag, "forecast": {str(d.date()): round(float(v), 1) for d, v in pred.items()}}
