"""P4 — continuous training: new data -> drift check -> retrain -> champion/challenger -> serve.

detect_drift exits 99 when Evidently finds no drift: the BashOperator then marks it
*skipped*, so retrain/promote are skipped too and the current champion stays in production.
"""
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PY = "/opt/lab-venv/bin/python"
ENV = {"LAB_RUN_ID": "{{ dag.dag_id }}__{{ run_id }}"}


def step(task_id: str, module: str, **kwargs) -> BashOperator:
    return BashOperator(task_id=task_id, bash_command=f"cd /opt/lab && {PY} -m {module}",
                        env=ENV, append_env=True, **kwargs)


with DAG(
    "energy_ct",
    start_date=datetime(2026, 1, 1),
    schedule=None,  # in production: "@daily", or triggered when a new batch lands
    catchup=False,
    params={"drift_kind": Param("level", enum=["none", "level", "trend", "noise", "heatwave"]),
            "magnitude": Param(0.2, type="number"),
            "order": Param("2,1,2", type="string"),
            "seasonal": Param("1,0,1,7", type="string")},
    tags=["P4", "continuous-training"],
):
    ingest = step("ingest_new_data",
                  "src.drift simulate --kind {{ params.drift_kind }} --magnitude {{ params.magnitude }}")
    detect = step("detect_drift", "src.drift detect --gate", skip_on_exit_code=99)
    retrain = step("retrain", "src.train --order {{ params.order }} --seasonal {{ params.seasonal }}")
    promote = step("promote", "src.promote")
    smoke = BashOperator(
        task_id="smoke_test",
        bash_command="curl -sf -X POST http://bento:3000/forecast "
                     "-H 'Content-Type: application/json' -d '{\"horizon\": 7}'")
    report = step("trace_report", "src.trace_view", trigger_rule="all_done")

    ingest >> detect >> retrain >> promote >> smoke >> report
