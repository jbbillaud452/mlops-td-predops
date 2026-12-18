# Repository structure

The lab itself is in [LAB.md](../LAB.md); how to start the stack is in the [README](../README.md).

## What happens

Airflow chains the steps: new data → monitoring of the model in production → retraining if needed →
comparison with the model in production → the better one is served. MLflow keeps track of every training
and every check.

## The tools

| Tool | What it is for | What you do with it | Address |
|---|---|---|---|
| **Airflow** | Chain the steps, each one in its own container | complete a pipeline, trigger runs, read the logs and the values passed between steps | http://localhost:8080 |
| **MLflow** | Keep track of the trainings and pick the model in production | log metrics, parameters and figures; compare runs; manage the versions and the `champion` alias | http://localhost:5000 |
| **Evidently** | Detect a change in the data | read its drift reports, stored in MLflow | in MLflow, or http://localhost:8003 |
| **BentoML** | Serve the model in production as an API | check which model answers, before and after a change | http://localhost:8002 |

To go further: [Airflow](airflow.md), [Evidently](evidently.md) and [the CI/CD/CT loop](cicdct.md) in 5 minutes.

## What matters to you

```
LAB.md, REPORT.md          the lab, and your report
src/                       the ML code
  pipeline_steps/
    training/              training and MLflow tracking
    model_promotion_decision.py, register_champion.py   choosing and registering the model in production
    monitoring/            drift detection and the decision to retrain
deploy/airflow/dags/       the Airflow pipelines
tests/                     unit tests: python -m pytest -q
tools/export_mlflow.py     exports your MLflow runs for your submission
```

The rest (`docker/`, `deploy/compose/`, `bootstrap/`…) runs the stack: you do not need to touch it.

The parts to complete are marked `# TODO:`. To list them all: `grep -rn "TODO:" src deploy/airflow/dags`.

To run the tests locally, you need **Python 3.12**.

To start over from a clean stack (runs, models, data and Airflow history erased, your code kept):
`./reset.sh`, then `./start.sh`.

## Submission

Work in your own fork. Your submission is a pull request to `main` of this repository, titled
`Lab: <First name> <Last name>`, with your code, `REPORT.md` and `evidence/mlflow_runs.json` (see LAB.md,
Part 5). It is graded, never merged. In your fork's Actions tab (enable it once), **lab-checks** checks
your branch on demand.
