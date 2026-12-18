"""Exporte vos traces MLflow dans evidence/mlflow_runs.json, à commiter avec votre code (Part 5 du LAB).

    python tools/export_mlflow.py                      # MLflow sur http://localhost:5000
    MLFLOW_TRACKING_URI=http://... python tools/export_mlflow.py

Exporte, pour les expériences du TD : paramètres, métriques, tags, artefacts et données d'entrée de
chaque run ; et pour le registre : les versions du modèle, leurs tags et leurs alias. Pas les artefacts
eux-mêmes : seulement leurs chemins.
"""
import json
import os
from pathlib import Path

from mlflow.tracking import MlflowClient

EXPERIMENTS = ["energy_forecast_arima", "energy_monitoring"]
MODEL_NAME = "energy_forecaster"
OUT = Path(__file__).resolve().parents[1] / "evidence" / "mlflow_runs.json"


def artifacts(client: MlflowClient, run_id: str, path: str = "") -> list[str]:
    """Chemins de tous les artefacts du run (récursif). Vide si le stockage n'est pas joignable."""
    try:
        items = client.list_artifacts(run_id, path or None)
    except Exception as e:  # identifiants S3 absents, par exemple : l'export reste utile sans
        print(f"⚠️  artefacts du run {run_id} non listés : {e.__class__.__name__}")
        return []
    out = []
    for item in items:
        out.extend(artifacts(client, run_id, item.path) if item.is_dir else [item.path])
    return out


def export_runs(client: MlflowClient) -> dict:
    result = {}
    for name in EXPERIMENTS:
        experiment = client.get_experiment_by_name(name)
        if experiment is None:
            result[name] = []
            continue
        runs = client.search_runs([experiment.experiment_id], order_by=["attributes.start_time ASC"],
                                  max_results=1000)
        result[name] = [{
            "run_id": r.info.run_id, "run_name": r.info.run_name, "status": r.info.status,
            "start_time": r.info.start_time,
            "params": r.data.params, "metrics": r.data.metrics,
            "tags": {k: v for k, v in r.data.tags.items() if not k.startswith("mlflow.")},
            "inputs": [d.dataset.name for d in (r.inputs.dataset_inputs if r.inputs else [])],
            "models": [m.model_id for m in (r.outputs.model_outputs if r.outputs else [])],
            "artifacts": artifacts(client, r.info.run_id),
        } for r in runs]
    return result


def export_registry(client: MlflowClient) -> dict:
    try:
        model = client.get_registered_model(MODEL_NAME)
    except Exception:
        return {"aliases": {}, "versions": []}
    versions = client.search_model_versions(f"name = '{MODEL_NAME}'")
    return {"aliases": dict(model.aliases),
            "versions": sorted(({"version": str(v.version), "run_id": v.run_id, "tags": v.tags,
                                 "aliases": list(v.aliases), "creation_timestamp": v.creation_timestamp}
                                for v in versions), key=lambda v: int(v["version"]))}


def main() -> None:
    os.environ.setdefault("MLFLOW_TRACKING_URI", "http://localhost:5000")
    # Identifiants du stockage S3 de la stack, pour lister les artefacts depuis le poste
    os.environ.setdefault("MLFLOW_S3_ENDPOINT_URL", "http://localhost:9000")
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "predops")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "predops123")
    client = MlflowClient()
    evidence = {"tracking_uri": os.environ["MLFLOW_TRACKING_URI"], "runs": export_runs(client),
                "registry": export_registry(client)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(evidence, indent=1, sort_keys=True, default=str))
    counts = ", ".join(f"{k}: {len(v)} runs" for k, v in evidence["runs"].items())
    print(f"✅ {OUT.relative_to(OUT.parents[1])} : {counts}, {len(evidence['registry']['versions'])} versions")


if __name__ == "__main__":
    main()
