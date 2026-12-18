import pandas as pd
import pytest

from src.data_module import energy_data as data
from src.models_module import energy_forecaster as model
from src.pipeline_steps.model_promotion_decision import decide, should_promote_model

BASE = {"mae": 20.0, "rmse": 25.0, "mape": 2.0}


def test_arima_is_reasonable():
    y_train, y_test = data.train_test(data.synthetic())
    res = model.fit(y_train, (1, 1, 1), (0, 0, 0, 0))
    mae = model.metrics(y_test, model.forecast(res, y_train, len(y_test)))["mae"]
    assert mae < (y_test - y_train.mean()).abs().mean() * 1.5


@pytest.mark.parametrize("change, expected", [
    ({}, True),                              # équivalent : on garde le plus récent
    ({"mae": 15.0}, True),
    ({"mae": 20.5}, False),                  # la MAE ne doit pas régresser
    ({"mae": 19.0, "rmse": 25.2}, True),     # sous la tolérance
    ({"mae": 19.0, "rmse": 30.0}, False),    # quelques grosses erreurs
    ({"mae": 19.0, "mape": 2.5}, False),
])
def test_should_promote_model(change, expected):
    assert should_promote_model(BASE, BASE | change) is expected


def test_first_deployment_is_promoted(monkeypatch):
    import src.pipeline_steps.model_promotion_decision as promotion
    monkeypatch.setattr(promotion, "load_champion", lambda: None)
    assert decide("new", "") is True
