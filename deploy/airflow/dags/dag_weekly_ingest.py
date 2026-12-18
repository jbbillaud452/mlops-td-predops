"""Ingestion hebdomadaire : ajoute la semaine suivante de la série brute (7 jours), puis la prétraite.

Le prétraitement émet l'asset PREPROCESSED, qui déclenche energy_monitoring : le champion est surveillé
chaque semaine et réentraîné s'il se dégrade. En pause à la création : l'activer après energy_create_dataset.
"""
from airflow.sdk import dag

from common_task import DEFAULT_ARGS, TAGS, dataprep_task, end_pipeline_task, preprocess_task, start_pipeline_task


@dag(dag_id="energy_weekly_ingest", schedule="@weekly", catchup=False, default_args=DEFAULT_ARGS,
     is_paused_upon_creation=True, max_active_runs=1, tags=TAGS, doc_md=__doc__)
def weekly_ingest_dag():
    ingest = dataprep_task("ingest_next_week", "enrich_dataset", pull=["raw", "dataset"], push="dataset",
                           env={"N_NEW_DAYS": "7", "DRIFT_KIND": "none"})
    start_pipeline_task() >> ingest >> preprocess_task() >> end_pipeline_task()


dag = weekly_ingest_dag()
