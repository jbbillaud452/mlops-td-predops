"""Enregistre le modèle qui vient d'être déployé dans le registre MLflow et lui donne l'alias champion.

Lancé après le redémarrage de model-serving : l'alias désigne toujours le modèle en service, et
model_promotion_decision compare chaque nouveau candidat à ce champion.
"""
import json

import mlflow
from mlflow.tracking import MlflowClient

from src.pipeline_steps.training.train_energy_model_with_drift import MODEL_NAME
from src.utils.common_utils import get_workdir

CHAMPION = "champion"


def register(run_id: str) -> str:
    client = MlflowClient()
    run = client.get_run(run_id)
    if not run.outputs or not run.outputs.model_outputs:
        raise RuntimeError(f"aucun modèle associé au run {run_id}")
    model_uri = f"models:/{run.outputs.model_outputs[0].model_id}"
    # TODO: Part 2 — register the model of this run and make it the champion.
    #   - mlflow.register_model(model_uri, MODEL_NAME) creates a new version;
    #   - point the alias CHAMPION at it (client.set_registered_model_alias);
    #   - tag the version: validation_status=approved, mae=<the run's mae>, and compared_to=<the run's
    #     compared_to_run tag, "none" for a first deployment>, so that the registry tells why it was promoted.
    #   Return the version number.
    raise NotImplementedError("TODO: Part 2")
    print(f"🏆 {MODEL_NAME} v{version} (run {run_id}) : alias {CHAMPION}")
    return version


if __name__ == "__main__":
    register(json.loads((get_workdir() / "training_exports" / "run_id.json").read_text())["run_id"])
