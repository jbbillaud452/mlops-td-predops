"""Le script d'entraînement et l'enregistrement du champion, contre un MLflow local (fichiers)."""
import json

import mlflow
import pytest
from mlflow.tracking import MlflowClient

from src.data_module import energy_data as data


@pytest.fixture
def local_mlflow(workdir, monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{workdir}/mlflow.db")
    monkeypatch.setenv("DRIFT_DETECTOR_URL", "http://127.0.0.1:9")      # indisponible : non bloquant
    monkeypatch.setenv("ARIMA_ORDER", "1,0,1")
    monkeypatch.setenv("ARIMA_SEASONAL", "1,0,0,7")
    monkeypatch.setenv("TRIGGER", "test")
    mlflow.set_tracking_uri(f"sqlite:///{workdir}/mlflow.db")
    data.write_csv(data.synthetic(days=800), workdir / "data" / data.PREPROCESSED_FILE)
    yield workdir
    mlflow.set_tracking_uri(None)


def test_training_run_is_fully_tracked(local_mlflow):
    from src.pipeline_steps.training import train_energy_model_with_drift as train
    run = MlflowClient().get_run(train.main())
    assert {"order", "seasonal_order", "n_train", "n_test", "train_end", "data_end"} <= set(run.data.params)
    assert {"mae", "rmse", "mape", "aic"} <= set(run.data.metrics)
    assert run.data.tags["trigger"] == "test" and len(run.data.tags["data_version"]) == 12
    assert run.inputs.dataset_inputs, "les données d'entraînement doivent être loguées (mlflow.log_input)"
    artifacts = {a.path for a in MlflowClient().list_artifacts(run.info.run_id, "eval")}
    assert {"eval/forecast.png", "eval/residuals.png"} <= artifacts
    assert run.outputs.model_outputs, "le modèle doit être logué"


def test_register_champion_sets_alias_and_tags(local_mlflow):
    from src.pipeline_steps import register_champion
    from src.pipeline_steps.training import train_energy_model_with_drift as train
    run_id = train.main()
    version = register_champion.register(run_id)
    client = MlflowClient()
    champion = client.get_model_version_by_alias(train.MODEL_NAME, register_champion.CHAMPION)
    assert str(champion.version) == str(version) and champion.run_id == run_id
    assert champion.tags["validation_status"] == "approved" and champion.tags["compared_to"] == "none"
    assert float(champion.tags["mae"]) == pytest.approx(client.get_run(run_id).data.metrics["mae"])


def test_monitoring_retrains_a_degraded_champion(local_mlflow):
    from src.pipeline_steps import register_champion
    from src.pipeline_steps.monitoring import monitor_champion as monitoring
    from src.pipeline_steps.training import train_energy_model_with_drift as train
    assert monitoring.main() == "retrain"                       # pas encore de champion
    register_champion.register(train.main())

    path = local_mlflow / "data" / data.PREPROCESSED_FILE
    assert monitoring.main() == "ok"                            # rien de nouveau depuis l'entraînement
    df = data.synthetic(days=860)
    df.iloc[-60:, df.columns.get_loc(data.TARGET)] += 8         # +8 GW sur les jours inédits
    data.write_csv(df, path)
    assert monitoring.main() == "retrain"

    run = mlflow.search_runs(experiment_names=[monitoring.EXPERIMENT], order_by=["start_time DESC"]).iloc[0]
    assert run["tags.action"] == "retrain" and run["metrics.model_drift_detected"] == 1.0
