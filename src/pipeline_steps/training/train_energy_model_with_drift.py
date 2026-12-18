"""Entraîne l'ARIMA, trace le run dans MLflow et envoie son évaluation au drift-detector (rapport
Evidently de régression du candidat, sans décision). La décision de réentraîner est prise par
energy_monitoring (src/pipeline_steps/monitoring/monitor_champion.py).

Variables d'environnement : ARIMA_ORDER, ARIMA_SEASONAL, DRIFT_DETECTOR_URL, DRIFT_THRESHOLD.
Sortie : $WORKDIR/training_exports/run_id.json, lu par les tâches suivantes du DAG.
"""
import hashlib
import json
import os
from datetime import datetime, timezone

import mlflow
import pandas as pd
import requests

from src.data_module import energy_data as data
from src.models_module import energy_forecaster as model
from src.utils.common_utils import get_data_dir, get_workdir

EXPERIMENT = "energy_forecast_arima"
MODEL_NAME = "energy_forecaster"


def dataset_version(df: pd.DataFrame) -> str:
    """Empreinte courte du jeu de données : deux runs entraînés sur les mêmes données ont la même."""
    return hashlib.sha256(pd.util.hash_pandas_object(df).values.tobytes()).hexdigest()[:12]


def check_drift(run_id: str, y_test, y_pred, scores: dict) -> None:
    """Un drift-detector indisponible ne doit pas faire échouer l'entraînement."""
    url = os.getenv("DRIFT_DETECTOR_URL", "http://localhost:8003")
    try:
        r = requests.post(
            f"{url}/log-evaluation",
            params={"drift_threshold": float(os.getenv("DRIFT_THRESHOLD", "0.2"))},
            json={"run_id": run_id, "timestamp": datetime.now(timezone.utc).isoformat(),
                  "dates": [str(d.date()) for d in y_test.index],
                  "y_true": y_test.tolist(), "y_pred": y_pred.tolist(), "metrics": scores},
            timeout=60)
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"⚠️  drift-detector indisponible, entraînement poursuivi sans détection : {e}")
        return
    report = r.json()
    mlflow.log_metrics({"drift_detected": float(report["drift_detected"]),
                        "mae_increase": report["mae_increase"],
                        "reference_mae": report["reference_mae"]})
    print(f"📊 drift : {'⚠️  OUI' if report['drift_detected'] else '✅ NON'} "
          f"(MAE {report['current_mae']:.1f}, référence {report['reference_mae']:.1f}, "
          f"hausse {report['mae_increase']:.1%}, seuil {report['drift_threshold']:.0%})")


def main() -> str:
    order = model.parse_order(os.getenv("ARIMA_ORDER", "2,0,1"), 3)
    seasonal = model.parse_order(os.getenv("ARIMA_SEASONAL", "1,1,1,7"), 4)
    df = data.read_csv(get_data_dir() / data.PREPROCESSED_FILE)
    y_train, y_test = data.train_test(df)

    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"arima{order}x{seasonal}") as run:
        run_id = run.info.run_id
        res = model.fit(y_train, order, seasonal)
        y_pred = model.forecast(res, y_train, len(y_test))
        scores = model.metrics(y_test, y_pred)
        # Le modèle servi connaît aussi les jours de test (paramètres inchangés, sans refit) :
        # ses prévisions partent du lendemain de la dernière observation.
        served = res.append(y_test, refit=False)

        # TODO: Part 1 — track this run in MLflow, so that it can be compared and reproduced.
        #   - parameters: model_type, order, seasonal_order, n_train, n_test, train_end, data_end
        #     (data_end = last date of y_test: the monitoring DAG reads it to find the days the model never saw);
        #   - metrics: the scores (mae, rmse, mape) and the AIC of `res`;
        #   - tags: data_version (dataset_version(df)) and trigger (os.getenv("TRIGGER", "manual"));
        #   - the training data as a run input: mlflow.data.from_pandas(...) then mlflow.log_input(...);
        #   - figures: model.plot(...) as eval/forecast.png and model.plot_residuals(...) as eval/residuals.png;
        #   - the model: mlflow.statsmodels.log_model(served, name=MODEL_NAME).
        raise NotImplementedError("TODO: Part 1")
        mlflow.log_dict(scores, "eval/metrics_energy.json")

        lineage = get_workdir() / "lineage" / "lineage.json"
        if lineage.exists():
            mlflow.log_artifact(str(lineage))

        check_drift(run_id, y_test, y_pred, scores)

    print(f"✅ run {run_id} : {scores}")
    return run_id


if __name__ == "__main__":
    new_run_id = main()
    out = get_workdir() / "training_exports" / "run_id.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"run_id": new_run_id}))
