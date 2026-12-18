"""Le nouveau modèle remplace-t-il le champion (alias MLflow du modèle en service) ?
Affiche "true" ou "false" (lu par XCom).

Chaque run MLflow a été évalué sur ses propres 30 derniers jours : ces métriques ne sont pas
comparables dès que les données ont changé. On réévalue donc les deux modèles sur la même fenêtre.
"""
import json
import os

import mlflow
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient

from src.data_module import energy_data as data
from src.models_module import energy_forecaster as model
from src.pipeline_steps.register_champion import CHAMPION
from src.pipeline_steps.training.train_energy_model_with_drift import MODEL_NAME
from src.utils.common_utils import get_data_dir, get_workdir


def load_run_model(run_id: str):
    run = MlflowClient().get_run(run_id)
    if not run.outputs or not run.outputs.model_outputs:
        raise RuntimeError(f"aucun modèle associé au run {run_id}")
    return mlflow.statsmodels.load_model(f"models:/{run.outputs.model_outputs[0].model_id}")


def should_promote_model(baseline: dict, candidate: dict,
                         max_increase_rmse: float = 0.02, max_increase_mape: float = 0.02) -> bool:
    """Métriques d'erreur : plus bas = mieux.

    - la MAE ne doit pas régresser ;
    - RMSE et MAPE ne doivent pas augmenter au-delà d'une tolérance relative.
    """
    # TODO: Part 2 — return True if the candidate should replace the champion.
    #   Both dicts hold mae, rmse and mape, computed on the same 30 days. The MAE must not regress
    #   (allow a 1e-6 relative tolerance for rounding); RMSE and MAPE may increase by at most
    #   max_increase_rmse and max_increase_mape (relative).
    raise NotImplementedError("TODO: Part 2")


def load_champion():
    """(modèle, run_id) du champion du registre MLflow, None s'il n'y en a pas encore."""
    try:
        version = MlflowClient().get_model_version_by_alias(MODEL_NAME, CHAMPION)
    except MlflowException as e:
        if e.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        return None
    return mlflow.statsmodels.load_model(f"models:/{MODEL_NAME}@{CHAMPION}"), version.run_id


def load_baseline(current_run_id: str):
    """Le champion ; à défaut (stack antérieure au registre), le modèle en service."""
    champion = load_champion()
    if champion or not current_run_id:
        return champion
    try:
        return load_run_model(current_run_id), current_run_id
    except MlflowException as e:
        if e.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        print(f"⚠️  le run {current_run_id} du modèle en service n'existe plus dans MLflow")
        return None


def decide(new_run_id: str, current_run_id: str) -> bool:
    baseline = load_baseline(current_run_id)
    if baseline is None:
        print("🆕 aucun champion ni modèle en service : premier déploiement")
        return True
    baseline_model, baseline_run_id = baseline
    y_train, y_test = data.train_test(data.read_csv(get_data_dir() / data.PREPROCESSED_FILE))

    def score(m):
        return model.metrics(y_test, model.forecast(m, y_train, len(y_test)))

    base, cand = score(baseline_model), score(load_run_model(new_run_id))
    promote = should_promote_model(base, cand)
    print(f"champion ({baseline_run_id}) : {base}\ncandidat : {cand}")
    # Évaluation sur la même fenêtre, gardée dans le run du candidat
    with mlflow.start_run(run_id=new_run_id):
        mlflow.log_metrics({f"champion_{k}": v for k, v in base.items()}
                           | {f"same_window_{k}": v for k, v in cand.items()} | {"promoted": float(promote)})
        mlflow.set_tag("compared_to_run", baseline_run_id)
    return promote


if __name__ == "__main__":
    run_id = json.loads((get_workdir() / "training_exports" / "run_id.json").read_text())["run_id"]
    promote = decide(run_id, os.getenv("MODEL_RUN_ID", "").strip())
    # IMPORTANT : dernière ligne de la sortie, récupérée par XCom
    print(str(promote).lower(), flush=True)
