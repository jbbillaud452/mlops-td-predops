"""Charge les DAGs dans Airflow et vérifie les parties à compléter. À lancer dans l'image Airflow :

    docker run --rm --entrypoint python -v "$PWD/deploy/airflow/dags:/dags:ro" \
      -v "$PWD/tools/check_dags.py:/check_dags.py:ro" ghcr.io/jbbillaud452/mlops-td-predops:airflow-latest \
      /check_dags.py /dags

Une ligne PASS/FAIL par contrôle ; code de sortie 1 si un contrôle échoue. Utilisé par le CI manuel
(.github/workflows/lab-checks.yml) et par la notation.
"""
import os
import sys

dags_dir = sys.argv[1]
sys.path.insert(0, dags_dir)
os.environ.setdefault("PROJECT_DIR", "/project")
from airflow.models.dagbag import DagBag  # noqa: E402

bag = DagBag(dags_dir, include_examples=False)
checks = {"dags_import_without_error": not bag.import_errors}
train = bag.dags.get("energy_train_model")
if train:
    t = train.get_task("train_model")
    env = t.environment or {}
    checks["train_model_uses_trainer_image"] = str(t.image).endswith(":trainer-latest") or ":trainer-" in str(t.image)
    checks["train_model_mounts_volume_and_src"] = {m["Target"] for m in t.mounts} >= {"/app", "/src"}
    checks["train_model_command_trains"] = "train_energy_model_with_drift" in " ".join(map(str, t.command))
    checks["train_model_env_from_params"] = ("params.order" in env.get("ARIMA_ORDER", "")
                                              and "params.seasonal" in env.get("ARIMA_SEASONAL", ""))
    checks["model_comparison_pushes_xcom"] = bool(train.get_task("model_comparison").do_xcom_push)
else:
    checks["energy_train_model_loaded"] = False
checks["energy_monitoring_loaded"] = "energy_monitoring" in bag.dags
for name, ok in checks.items():
    print(f"{'PASS' if ok else 'FAIL'} {name}")
for path, err in bag.import_errors.items():
    print(f"  import error {path}: {err.splitlines()[-1]}")
sys.exit(0 if all(checks.values()) else 1)
