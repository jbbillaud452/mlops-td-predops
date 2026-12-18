"""Entraîne un ARIMA, le compare au champion MLflow et le déploie s'il est meilleur.

Déclenché par energy_monitoring quand le champion se dégrade (ou qu'il n'y en a pas encore),
ou à la main pour essayer d'autres ordres ARIMA.
"""
import os

import requests
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.empty import EmptyOperator
from airflow.providers.standard.operators.python import BranchPythonOperator
from airflow.sdk import Param, dag, task, task_group
from docker.types import Mount

from branching import branch_on_model_promotion
from common_task import (AIRFLOW_UID, DEFAULT_ARGS, DVC_REPO, TAGS, WORKDIR, airflow_mount,
                         ScriptDockerOperator, docker_common_args, dvc_mount, end_pipeline_task, image,
                         src_mount, start_pipeline_task)

COMPOSE = "docker compose -f /opt/airflow/compose/docker-compose.yml --profile serving"


def lineage_task():
    return DockerOperator(
        task_id="generate_data_lineage_json_file",
        image=image("dvc"),
        mounts=[dvc_mount(), Mount(source="predops_airflow_vol", target=f"{WORKDIR}/shared", type="volume")],
        command=["python", "/src/generate_data_lineage.py", "--project-root", DVC_REPO,
                 "--rev", "HEAD", "--out", f"{WORKDIR}/shared/lineage/"],
        **docker_common_args(),
    )


def training_task():
    args = docker_common_args()
    # TODO: Part 1 — complete the DockerOperator that trains the model.
    #   - image: the "trainer" image (image("trainer"));
    #   - mounts: the shared volume (airflow_mount()) and the repository's src/ (src_mount()), so that
    #     YOUR code runs in the container, not the one baked in the image;
    #   - command: pull the preprocessed bucket (python -m src.utils.sync_bucket preprocessed --mode pull),
    #     then run python -m src.pipeline_steps.training.train_energy_model_with_drift;
    #   - environment: add DRIFT_DETECTOR_URL (http://drift-detector:8003), ARIMA_ORDER and ARIMA_SEASONAL
    #     from the DAG params (Jinja: "{{ params.order }}"), DRIFT_THRESHOLD, and TRIGGER, the origin of
    #     the run: "{{ dag_run.conf.get('trigger', 'manual') }}".
    return DockerOperator(
        task_id="train_model",
        image="TODO",
        command=["echo", "TODO: train the model"],
        **args,
    )


@task()
def get_model_run_id_task() -> str:
    """Run MLflow du modèle en service, chaîne vide s'il n'y en a encore aucun."""
    import docker

    try:
        response = requests.get("http://model-serving:8002/metadata", timeout=5)
        response.raise_for_status()
        return response.json()["mlflow_run_id"]
    except requests.RequestException as e:
        print(f"model-serving ne répond pas ({e}), lecture du label de l'image déployée")
    try:
        latest = docker.from_env().images.get(
            f"{os.getenv('IMAGE_REPO', 'jbbillaud/predops')}:energy-model-latest")
    except docker.errors.ImageNotFound:
        return ""
    return latest.labels["io.mlflow.run_id"]


def model_comparison_task():
    args = docker_common_args()
    args["environment"]["MODEL_RUN_ID"] = "{{ ti.xcom_pull(task_ids='get_model_run_id_task') }}"
    return DockerOperator(
        task_id="model_comparison",
        image=image("trainer"),
        mounts=[airflow_mount(), *src_mount()],
        command=["python", "-m", "src.pipeline_steps.model_promotion_decision"],
        # TODO: Part 2 — the script prints "true" or "false" as its last line: make this task push
        #   its output to XCom, so that branch_on_model_promotion (branching.py) can read it.
        do_xcom_push=False,
        **args,
    )


def build_model_task():
    args = docker_common_args()
    args["user"] = f"{AIRFLOW_UID}:{os.getenv('DOCKER_GID', '1001')}"  # accès au socket Docker
    return ScriptDockerOperator(
        task_id="build_model",
        image=image("bentoml"),
        command=["sh", "/model_serving/model_building.sh"],
        mounts=[Mount(source="/var/run/docker.sock", target="/var/run/docker.sock", type="bind"), airflow_mount()],
        **args,
    )


def register_champion_task():
    """Après un déploiement réussi : version du registre MLflow + alias champion."""
    return DockerOperator(
        task_id="register_champion",
        image=image("trainer"),
        mounts=[airflow_mount(), *src_mount()],
        command=["python", "-m", "src.pipeline_steps.register_champion"],
        **docker_common_args(),
    )


@task_group(group_id="promote_model")
def promote_model_group():
    stop = BashOperator(task_id="stop_model_serving", bash_command=f"{COMPOSE} stop model-serving")
    start = BashOperator(task_id="start_model_serving", bash_command=f"{COMPOSE} up -d --no-deps model-serving")
    keep = BashOperator(task_id="keep_current_model",
                        bash_command='echo "Conservation du modèle en cours d\'utilisation"')
    end = EmptyOperator(task_id="end_model_promote_gp", trigger_rule="none_failed_min_one_success")

    stop >> build_model_task() >> start >> register_champion_task() >> end
    keep >> end


@dag(dag_id="energy_train_model", schedule=None, catchup=False, default_args=DEFAULT_ARGS,
     max_active_runs=1,  # les tâches partagent le même volume
     tags=TAGS + ["training"], doc_md=__doc__,
     params={"order": Param("2,0,1", type="string", pattern=r"^\d+,\d+,\d+$", description="ARIMA p,d,q"),
             "seasonal": Param("1,1,1,7", type="string", pattern=r"^\d+,\d+,\d+,\d+$", description="P,D,Q,s"),
             "drift_threshold": Param(0.2, type="number", description="Hausse relative de MAE tolérée")})
def training_pipeline_dag():
    branch = BranchPythonOperator(task_id="branch_model_decision", python_callable=branch_on_model_promotion)
    (start_pipeline_task() >> lineage_task() >> training_task() >> get_model_run_id_task()
     >> model_comparison_task() >> branch >> promote_model_group() >> end_pipeline_task())


dag = training_pipeline_dag()
