"""Crée le dataset initial à partir des données brutes, puis le prétraite."""
from airflow.sdk import dag

from common_task import DEFAULT_ARGS, TAGS, dataprep_task, end_pipeline_task, preprocess_task, start_pipeline_task


@dag(dag_id="energy_create_dataset", schedule=None, catchup=False, default_args=DEFAULT_ARGS,
     tags=TAGS, doc_md=__doc__)
def create_dataset_dag():
    dataset = dataprep_task("create_dataset", "make_original_dataset", pull=["raw"], push="dataset")
    start_pipeline_task() >> dataset >> preprocess_task() >> end_pipeline_task()


dag = create_dataset_dag()
