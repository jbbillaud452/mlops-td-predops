"""Ajoute de nouveaux jours de consommation au dataset, avec une dérive simulée facultative."""
from airflow.sdk import Param, dag

from common_task import DEFAULT_ARGS, TAGS, dataprep_task, end_pipeline_task, preprocess_task, start_pipeline_task


@dag(dag_id="energy_enrich_dataset", schedule=None, catchup=False, default_args=DEFAULT_ARGS,
     tags=TAGS, doc_md=__doc__,
     params={"n_days": Param(60, type="integer", minimum=1, description="Jours à ajouter"),
             "drift_kind": Param("none", enum=["none", "level", "trend", "noise", "heatwave"]),
             "magnitude": Param(0.2, type="number")})
def enrich_dataset_dag():
    enrich = dataprep_task(
        "enrich_dataset", "enrich_dataset", pull=["raw", "dataset"], push="dataset",
        env={"N_NEW_DAYS": "{{ params.n_days }}", "DRIFT_KIND": "{{ params.drift_kind }}",
             "DRIFT_MAGNITUDE": "{{ params.magnitude }}"})
    start_pipeline_task() >> enrich >> preprocess_task() >> end_pipeline_task()


dag = enrich_dataset_dag()
