import pandas as pd
import pytest

from src.data_module import energy_data as data
from src.models_module import energy_forecaster as model
from src.pipeline_steps.monitoring.monitor_champion import (YEAR, decide_action, drift_windows, model_drift,
                                                           unseen_window)


@pytest.mark.parametrize("model_drift_, data_drift_, expected", [
    (True, True, "retrain"),
    (True, False, "retrain"),
    (False, True, "alert"),     # les données bougent mais la prévision tient
    (False, False, "ok"),
])
def test_decide_action(model_drift_, data_drift_, expected):
    assert decide_action(model_drift_, data_drift_) == expected


def test_data_drift_windows_compare_the_same_season():
    df = data.synthetic()
    reference, current = drift_windows(df)
    assert len(current) == data.N_TEST and (current.index - reference.index == pd.Timedelta(days=YEAR)).all()
    assert (current.index.dayofweek == reference.index.dayofweek).all()
    assert drift_windows(df.iloc[-300:]) is None   # moins d'un an d'historique


def test_unseen_window_keeps_only_days_after_the_champion():
    y = data.synthetic()[data.TARGET]
    data_end = str(y.index[-61].date())                    # le champion a vu tout sauf les 60 derniers jours
    history, unseen = unseen_window(y, data_end)
    assert len(unseen) == data.N_TEST and unseen.index[-1] == y.index[-1]
    assert history.index[-1] + pd.Timedelta(days=1) == unseen.index[0]
    assert unseen_window(y, str(y.index[-1].date()))[1].empty   # rien de nouveau


class FakeRun:
    def __init__(self, data_end, mae):
        self.data = type("D", (), {"params": {"data_end": data_end}, "metrics": {"mae": mae}})()


def test_model_drift_flags_a_degraded_champion():
    df = data.synthetic()
    y_train, y_test = data.train_test(df.iloc[:-60])
    res = model.fit(y_train, (1, 0, 1), (1, 0, 0, 7))
    champion = res.append(y_test, refit=False)
    mae = model.metrics(y_test, model.forecast(res, y_train, len(y_test)))["mae"]
    run = FakeRun(str(y_test.index[-1].date()), mae)

    y = df[data.TARGET].copy()
    assert model_drift(champion, run, y, 0.5)["unseen_days"] == data.N_TEST
    y.iloc[-60:] = y.iloc[-60:] + 8                         # nouveau gros consommateur : +8 GW
    md = model_drift(champion, run, y, 0.2)
    assert md["drift"] and md["mae_increase"] > 0.2
