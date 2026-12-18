"""Configuration et tâches partagées par les DAGs. Chaque étape ML tourne dans son propre conteneur."""
import os

from airflow.providers.docker.operators.docker import DockerOperator
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Asset, timezone
from docker.types import Mount

WORKDIR = os.getenv("WORKDIR", "/app")
DVC_REPO = f"{WORKDIR}/dvc_data/mlops-td-predops"
AIRFLOW_UID = os.getenv("AIRFLOW_UID", "50000")

DEFAULT_ARGS = {
    "owner": "predops-team",
    "start_date": timezone.datetime(2025, 1, 1),
    "retries": 0,  # pas de retry : on veut voir l'erreur tout de suite
}
TAGS = ["mlops", "energy", "docker"]
# Émis à chaque prétraitement (création, enrichissement, ingestion hebdomadaire) : déclenche l'entraînement
PREPROCESSED = Asset("s3://preprocessed/preprocessed_energy.csv")


class ScriptDockerOperator(DockerOperator):
    """DockerOperator dont la commande lance un script .sh de l'image.

    Sinon Airflow prend « /chemin/script.sh » pour un fichier template Jinja à charger depuis le dossier
    des DAGs, et la tâche échoue. Les {{ ... }} de la commande restent rendus.
    """
    template_ext = ()


def image(role: str) -> str:
    return f"{os.getenv('IMAGE_REPO', 'jbbillaud/predops')}:{role}-{os.getenv('IMAGE_TAG', 'latest')}"


def dvc_mount() -> Mount:
    return Mount(source="predops_dvc_data", target=f"{WORKDIR}/dvc_data", type="volume")


def airflow_mount() -> Mount:
    """Volume partagé entre les tâches du DAG d'entraînement (données, lineage, run_id)."""
    return Mount(source="predops_airflow_vol", target=WORKDIR, type="volume")


def src_mount() -> list[Mount]:
    """Le code `src/` du dépôt, monté par-dessus celui de l'image (bind mount, comme en dev).

    Les modifications de `src/` s'appliquent ainsi sans reconstruire l'image : c'est le code du dépôt
    cloné qui tourne. En production, le code est intégré à l'image au build et PROJECT_DIR reste vide.
    """
    project_dir = os.getenv("PROJECT_DIR", "").strip()
    if not project_dir:
        return []
    return [Mount(source=f"{project_dir}/src", target="/src", type="bind", read_only=True)]


def docker_common_args() -> dict:
    access_key, secret_key = os.getenv("S3_ACCESS_KEY", ""), os.getenv("S3_SECRET_KEY", "")
    return {
        "api_version": "auto",
        "auto_remove": "success",
        "network_mode": "predops-network",
        "mount_tmp_dir": False,
        "user": f"{AIRFLOW_UID}:0",
        "environment": {
            "WORKDIR": WORKDIR,
            "IMAGE_REPO": os.getenv("IMAGE_REPO", "jbbillaud/predops"),
            "MLFLOW_TRACKING_URI": "http://mlflow-server:5000",
            "MLFLOW_S3_ENDPOINT_URL": "http://s3-storage:9000",
            "S3_ENDPOINT_URL": "http://s3-storage:9000",
            "S3_MLFLOW_BUCKET": os.getenv("S3_MLFLOW_BUCKET", "mlflow-artifacts"),
            "AWS_ACCESS_KEY_ID": access_key,
            "AWS_SECRET_ACCESS_KEY": secret_key,
            "AWS_DEFAULT_REGION": os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        },
    }


def start_pipeline_task():
    return BashOperator(task_id="start_pipeline", bash_command='echo "🚀 Démarrage du pipeline énergie"')


def end_pipeline_task():
    return BashOperator(task_id="end_pipeline", bash_command='echo "✅ Pipeline terminé avec succès"')


def dataprep_task(task_id: str, module: str, pull: list[str], push: str, env: dict | None = None,
                  outlets: list | None = None):
    """Télécharge les buckets `pull`, exécute un module de src.pipeline_steps.data, envoie `push`."""
    args = docker_common_args()
    args["environment"] |= env or {}
    steps = [f"python -m src.utils.sync_bucket {bucket} --mode pull" for bucket in pull]
    steps.append(f"python -m src.pipeline_steps.data.{module}")
    steps.append(f"python -m src.utils.sync_bucket {push} --mode push")
    return DockerOperator(task_id=task_id, image=image("dataprep"), mounts=src_mount(),
                          command=["sh", "-c", " && ".join(steps)], outlets=outlets or [], **args)


def preprocess_task():
    return dataprep_task("preprocessing", "preprocessing", pull=["dataset"], push="preprocessed",
                         outlets=[PREPROCESSED])
