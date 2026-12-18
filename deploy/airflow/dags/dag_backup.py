"""Sauvegarde buckets, rapports et bases dans le dépôt versionné, puis commit DVC + Git."""
import os

from airflow.providers.docker.operators.docker import DockerOperator
from airflow.sdk import dag
from docker.types import Mount

from common_task import (DEFAULT_ARGS, DVC_REPO, TAGS, WORKDIR, ScriptDockerOperator, docker_common_args, dvc_mount,
                         end_pipeline_task, image, start_pipeline_task)

DATA_DIR = f"{DVC_REPO}/data"


def s3_backup_task():
    return DockerOperator(
        task_id="backup_s3_buckets",
        image=image("dataprep"),
        mounts=[dvc_mount()],
        command=["python", "-m", "src.utils.s3_mirror", "backup", "--root", DATA_DIR],
        **docker_common_args(),
    )


def volume_backup_task(name: str):
    return DockerOperator(
        task_id=f"backup_{name}_volume",
        image=image("dvc"),
        mounts=[Mount(source=f"predops_{name}", target=f"{WORKDIR}/{name}", type="volume", read_only=True),
                dvc_mount()],
        command=["sh", "-ec", f"tar -czf {DATA_DIR}/{name}.tar.gz -C {WORKDIR} {name}; ls -lh {DATA_DIR}/{name}.tar.gz"],
        **docker_common_args(),
    )


def pg_dump_task(db_name: str):
    args = docker_common_args()
    args["environment"] = {"PGHOST": "postgres", "PGUSER": os.getenv("POSTGRES_USER", ""),
                           "PGPASSWORD": os.getenv("POSTGRES_PASSWORD", "")}
    out_dir = f"{DATA_DIR}/pg_backups"
    return DockerOperator(
        task_id=f"backup_{db_name}",
        image="postgres:17",
        mounts=[dvc_mount()],
        command=["sh", "-ec", f"mkdir -p {out_dir}; pg_dump -Fc -C -d {db_name} -f {out_dir}/{db_name}.dump; "
                              f"ls -lh {out_dir}"],
        **args,
    )


def commit_task():
    return ScriptDockerOperator(
        task_id="git_dvc_commit",
        image=image("dvc"),
        mounts=[dvc_mount()],
        command=["/src/dvc_commit.sh", DVC_REPO, "commit automatique depuis airflow"],
        **docker_common_args(),
    )


@dag(dag_id="energy_backup_pipeline", schedule=None, catchup=False, default_args=DEFAULT_ARGS,
     max_active_runs=1, tags=TAGS + ["backup"], doc_md=__doc__)
def backup_pipeline_dag():
    (start_pipeline_task()
     >> [s3_backup_task(), volume_backup_task("logs_and_reports")]
     >> pg_dump_task(os.getenv("MLFLOW_DB", "mlflow_db"))
     >> pg_dump_task(os.getenv("AIRFLOW_DB", "airflow_db"))
     >> commit_task()
     >> end_pipeline_task())


dag = backup_pipeline_dag()
