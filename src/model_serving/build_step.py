"""Importe le modèle d'un run MLflow dans le store BentoML (le runtime n'a pas besoin de MLflow)."""
import json
import os
from pathlib import Path

import bentoml
import mlflow
from mlflow.tracking import MlflowClient

HERE = Path(__file__).resolve().parent


def resolve_run_id() -> str:
    """MLFLOW_RUN_ID en priorité, sinon le run exporté par la tâche d'entraînement."""
    if os.getenv("MLFLOW_RUN_ID"):
        return os.environ["MLFLOW_RUN_ID"]
    path = Path(os.getenv("WORKDIR", "/app")) / "training_exports" / "run_id.json"
    return json.loads(path.read_text())["run_id"]


def main():
    run_id = resolve_run_id()
    run = MlflowClient().get_run(run_id)
    if not run.outputs or not run.outputs.model_outputs:
        raise RuntimeError(f"aucun modèle associé au run {run_id}")
    model_uri = f"models:/{run.outputs.model_outputs[0].model_id}"
    model = mlflow.statsmodels.load_model(model_uri)

    metrics = mlflow.artifacts.load_dict(f"{run.info.artifact_uri}/eval/metrics_energy.json")
    (HERE / "metrics_energy.json").write_text(json.dumps(metrics, indent=2))

    with bentoml.models.create(
            "energy_forecaster",
            labels={"stage": "production"},
            metadata={"mlflow.model_uri": model_uri, "mlflow.run_id": run_id,
                      "order": str(model.model.order), "seasonal": str(model.model.seasonal_order),
                      "data_end": run.data.params.get("data_end", "")}) as ref:
        model.save(ref.path_of("model.pkl"))

    (HERE / "bento_model_tag.txt").write_text(str(ref.tag))
    (HERE / ".env").write_text(f'export MLFLOW_RUN_ID="{run_id}"\nexport MODEL_URI="{model_uri}"\n')
    print(f"modèle enregistré dans BentoML : {ref.tag}")


if __name__ == "__main__":
    main()
