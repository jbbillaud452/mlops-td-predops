from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from conftest import load_app
from fastapi.testclient import TestClient


def evaluation(run_id: str, error: float) -> dict:
    y = [1000.0 + i for i in range(30)]
    return {"run_id": run_id, "timestamp": "2026-01-01T00:00:00",
            "dates": [f"2025-06-{d:02d}" for d in range(1, 31)], "y_true": y,
            "y_pred": [v + (error if i % 2 else -error) for i, v in enumerate(y)],
            "metrics": {"mae": error, "rmse": error, "mape": error / 10}}


def test_drift_detector(workdir):
    client = TestClient(load_app("drift-detector", "service").app)
    first = client.post("/log-evaluation", json=evaluation("run1", 10)).json()
    assert not first["drift_detected"]
    ok = client.post("/log-evaluation", json=evaluation("run2", 11)).json()
    assert not ok["drift_detected"]
    bad = client.post("/log-evaluation", json=evaluation("run3", 20)).json()
    assert bad["drift_detected"] and bad["mae_increase"] == pytest.approx(1.0)
    assert "<html" in client.get("/report/run3").text.lower()
    assert len(client.get("/history").json()["history"]) == 3
    assert "run3" in client.get("/").text
    assert client.get("/report/inconnu").status_code == 404


def window(days: int, shift: float = 0.0, seed: int = 0) -> dict:
    import numpy as np
    rng = np.random.default_rng(seed)
    return {"dates": [f"2025-06-{d:02d}" for d in range(1, days + 1)],
            "consumption": (1000 + shift + rng.normal(0, 20, days)).tolist(),
            "temperature": (15 + rng.normal(0, 2, days)).tolist()}


def test_drift_detector_data_drift(workdir):
    client = TestClient(load_app("drift-detector", "service").app)
    same = client.post("/log-data-drift", json={"run_id": "run1", "timestamp": "2026-01-01T00:00:00",
                                                "reference": window(30), "current": window(30, seed=1)}).json()
    assert not same["drift_detected"] and set(same["p_values"]) == {"consumption", "temperature"}
    shifted = client.post("/log-data-drift", json={"run_id": "run2", "timestamp": "2026-01-02T00:00:00",
                                                   "reference": window(30), "current": window(30, 200, 1)}).json()
    assert shifted["drift_detected"] and shifted["p_values"]["consumption"] < 0.05
    assert "<html" in client.get("/data-report/run2").text.lower()
    assert len(client.get("/history").json()["data_drift"]) == 2
    bad = {"run_id": "run3", "timestamp": "t", "reference": window(30), "current": {"dates": []}}
    assert client.post("/log-data-drift", json=bad).status_code == 422


def test_auth_service():
    client = TestClient(load_app("auth_service", "service").app)
    assert client.get("/check").status_code == 401
    assert client.get("/check", headers={"token": "100"}).status_code == 403
    assert client.get("/check", headers={"token": "456"}).headers["x-user-role"] == "user"
    assert client.get("/check/admin", headers={"token": "456"}).status_code == 403
    assert client.get("/check/admin", headers={"token": "123"}).status_code == 200


@pytest.fixture(scope="module")
def gateway_app():  # chargée une seule fois : ses métriques Prometheus sont globales
    return load_app("api-gateway", "app").app


@pytest.fixture
def gateway(gateway_app):
    http = MagicMock()
    http.__aenter__.return_value = http
    http.post = AsyncMock()
    client = TestClient(gateway_app)
    with patch("httpx.AsyncClient", return_value=http):
        yield client, http


def test_gateway_predict(gateway):
    client, http = gateway
    http.post.return_value = MagicMock(status_code=200, json=lambda: {
        "horizon": 1, "model": "m", "dates": ["2025-01-01"], "forecast": [1.0], "lower_95": [0.5], "upper_95": [1.5]})
    assert client.post("/predict", json={"horizon": 1}).json()["forecast"] == [1.0]
    assert http.post.call_args.kwargs["json"] == {"horizon": 1}
    assert client.post("/predict", json={"horizon": 0}).status_code == 422


def test_gateway_triggers_dag_with_conf(gateway):
    client, http = gateway
    http.post.return_value = MagicMock(status_code=200, json=lambda: {"access_token": "t"})
    r = client.post("/pipelines/enrich_dataset", json={"conf": {"drift_kind": "level"}})
    assert r.json()["dag_id"] == "energy_enrich_dataset"
    assert http.post.call_args.kwargs["json"]["conf"] == {"drift_kind": "level"}
    assert client.post("/pipelines/inconnu").status_code == 404
