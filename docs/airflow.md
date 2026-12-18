# Apache Airflow in 5 minutes

## What it is

Airflow is a **workflow orchestrator**: you describe a pipeline as a graph of tasks in Python
(a **DAG**, Directed Acyclic Graph). Airflow then decides **when** each task runs, **where** it runs,
what happens **when it fails**, and keeps a **history** of every run.

```python
@dag(dag_id="energy_train_model", schedule=None)
def training():
    lineage >> train >> compare >> branch >> [promote, keep]   # dependencies are plain Python operators
```

| Concept | In one line | In this lab |
|---------|-------------|-------------|
| DAG | the pipeline: tasks and their dependencies, plus a schedule | `deploy/airflow/dags/dag_*.py` |
| Task / Operator | one unit of work; an operator is a task template (Bash, Python, Docker, K8s, SQL…) | `DockerOperator`: each ML step runs in its own container |
| DAG run | one execution of the DAG, with its own `run_id`, params and logs | each trigger from the UI |
| Scheduler | creates DAG runs and queues tasks whose dependencies are met | the `airflow-scheduler` container |
| Executor | where tasks actually run (local processes, Celery workers, Kubernetes pods) | LocalExecutor |
| XCom | small values passed between tasks | the last line printed by a container (`true`/`false`, `retrain`/`alert`/`ok`) feeds a branch |
| Branching | a task chooses which downstream tasks run; the others are skipped | promote or keep; retrain, alert or do nothing |
| Params / templating | run-time configuration, Jinja `{{ params.x }}`, `{{ run_id }}` | ARIMA order, drift kind, thresholds |
| Trigger rules | when a task runs depending on its parents' states | `none_failed_min_one_success` joins the branches |
| Assets (ex-Datasets) | data-aware scheduling: "run when this table or file is updated" | each preprocessing triggers `energy_monitoring` |

Airflow 3 (2025) added a new React UI, **DAG versioning**, a **Task SDK** (tasks talk to an API
server, not to the metadata database), multi-language task execution and first-class assets.

## Main value proposition

> **Pipelines as code, with a production-grade scheduler, retries, backfills and a UI, for any tool.**

Airflow does not compute anything itself. It **coordinates** systems you already have (Spark, dbt,
SQL warehouses, Kubernetes, ML training scripts). It is also the de-facto standard: most data
platforms (Astronomer, Cloud Composer, MWAA) sell managed Airflow.

## Biggest strengths

- **Python-defined, versioned, reviewable pipelines.** DAGs live in git, so CI can test them.
- **Operational features for free**: scheduling, retries with backoff, SLAs and alerts, backfill of
  past periods, run history and logs per task, manual re-runs of a single failed task.
- **Huge ecosystem**: 1,000+ operators and hooks across 90+ provider packages (AWS, GCP, Azure, Databricks, Snowflake, Slack…).
- **Observable**: the grid and graph views show what ran, when, how long, and why it failed.
- **Scales out**: from a single machine (this lab) to Celery or Kubernetes executors running thousands of tasks.

## Biggest shortcomings

- **Not a data-passing framework.** Tasks are isolated processes, and XCom is meant for small values. Data goes
  through external storage, so you write that plumbing yourself (this lab: S3 buckets, a shared volume and the
  MLflow registry).
- **Dependency hell.** Airflow pins many libraries, so ML stacks often conflict with it. The usual fixes are
  `@task.virtualenv`, `DockerOperator` (this lab: one image per step) or `KubernetesPodOperator`.
- **Batch and schedule oriented.** It is not built for streaming or sub-minute latency. Event triggers exist (assets, sensors) but are coarse.
- **Heavy to operate.** A real deployment has a metadata DB, scheduler, API server, DAG processor, workers and triggerer.
- **No ML semantics.** Airflow has no notion of artifacts, lineage, experiments or caching of step outputs.
  That is what Kubeflow Pipelines, ZenML, Dagster (assets) or Metaflow add; here MLflow fills part of the gap.
- **Local testing is awkward**: you need a running Airflow to see a DAG behave end to end.

## When to pick something else

| Need | Consider |
|------|----------|
| ML pipelines with artifact lineage and caching on Kubernetes | Kubeflow Pipelines, ZenML, Flyte |
| Asset-centric data platform (tables, models as first-class objects) | Dagster |
| Pythonic, lightweight, dynamic flows | Prefect, Metaflow |
| Kubernetes-native CI-style workflows | Argo Workflows |
| Streaming | Kafka Streams, Flink |
