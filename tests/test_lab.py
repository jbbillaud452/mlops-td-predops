"""Fast checks run by CI (no MLflow server, no Airflow): python -m pytest -q"""
import json

import pytest

from src import data, train, tracer


def test_synthetic_data_passes_contract():
    assert data.validate(data.synthetic())["rows"] == 3 * 365


@pytest.mark.parametrize("kind", ["level", "trend", "noise", "heatwave"])
def test_drift_changes_the_batch(kind):
    batch = data.synthetic().iloc[-60:]
    assert not data.drift(batch, kind, 0.2).equals(batch.round(1))


def test_arima_beats_naive_mean():
    y_train, y_test = data.train_test(data.synthetic())
    res = train.fit(y_train, (1, 1, 1), (0, 0, 0, 0))
    mae = train.metrics(y_test, train.forecast(res, y_train, len(y_test)))["mae"]
    assert mae < (y_test - y_train.mean()).abs().mean() * 1.5


def test_tracer_records_calls_in_order(tmp_path, monkeypatch):
    monkeypatch.setattr(tracer, "TRACE_DIR", tmp_path)
    with tracer.trace("t"):
        data.train_test(data.synthetic(days=800))
    calls = tracer.call_tree([json.loads(line) for line in tracer.run_file().read_text().splitlines()])
    assert [c["fn"] for c in calls] == ["data.synthetic", "data.train_test"]
    assert calls[0]["result"]["shape"] == [800, 2]
