"""P2 — training pipeline: check the data, train + register an ARIMA, render the trace.

Every task runs a `python -m src.<module>` of the lab in the ML venv. The tracer writes all
function calls of all tasks of this DAG run into traces/<dag>__<run_id>.jsonl; the last
task turns it into an HTML page (lineage graph + call trees).
"""
from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

PY = "/opt/lab-venv/bin/python"  # ML stack venv, isolated from Airflow's own Python
ENV = {"LAB_RUN_ID": "{{ dag.dag_id }}__{{ run_id }}"}  # one trace file per DAG run


def step(task_id: str, module: str, **kwargs) -> BashOperator:
    return BashOperator(task_id=task_id, bash_command=f"cd /opt/lab && {PY} -m {module}",
                        env=ENV, append_env=True, **kwargs)


with DAG(
    "energy_training",
    start_date=datetime(2026, 1, 1),
    schedule=None,  # triggered by hand (or by CI after a merge)
    catchup=False,
    params={"order": Param("1,1,1", type="string", description="ARIMA p,d,q"),
            "seasonal": Param("0,0,0,0", type="string", description="P,D,Q,s - try 1,0,1,7")},
    tags=["P2", "training"],
):
    check = step("check_data", "src.data")
    train = step("train", "src.train --order {{ params.order }} --seasonal {{ params.seasonal }}")
    report = step("trace_report", "src.trace_view", trigger_rule="all_done")  # also after a failure

    check >> train >> report
