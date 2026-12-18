# The CI / CD / CT loop

![CI/CD/CT loop](cicdct_loop.svg)

A classic application changes only when its **code** changes. An ML system also changes when the
**data** changes, so it needs a third loop:

| Loop | Triggered by | Question it answers | Artifact it produces | In this lab |
|------|--------------|---------------------|----------------------|-------------|
| **CI**, Continuous Integration | a code change (push or PR) | Is the code correct? Does it build? | tested, versioned images | GitHub Actions, `tests/`, `docker/` |
| **CD**, Continuous Delivery | new images or pipeline versions | Are the *pipelines* and the *service* deployed and alive? | running Airflow DAGs and a serving endpoint | `start.sh`, `deploy/compose/`, `deploy/airflow/dags/` |
| **CT**, Continuous Training | new data, a schedule, or a drift alert | Is the *model* still good? If not, is a retrained one better? | a new model version, promoted or not | `energy_monitoring` → `energy_train_model` |

Google's MLOps maturity levels describe the same progression. **Level 0**: manual notebooks.
**Level 1**: automated CT pipeline (this lab, Parts 1 to 4). **Level 2**: the pipeline itself goes through
CI/CD (the whole diagram).

## Two things are deployed, not one

1. **The training pipeline** (DAG code and image), through CI then CD. It changes rarely and is reviewed by humans.
2. **The model**, through CT. It changes often and the decision is automated by a policy (champion vs challenger).

Confusing the two is the classic mistake: you don't open a pull request for each retrained model,
and you don't let a pipeline retrain itself into new code.

## The CT loop step by step

```mermaid
flowchart LR
  A[new data<br/>preprocessing] --> B{energy_monitoring<br/>model drift? data drift?}
  B -- retrain --> C[energy_train_model<br/>ARIMA → MLflow run]
  B -. "alert: data drift only" .-> H[alert, no retraining]
  B -. ok .-> I[nothing to do]
  C --> D{candidate beats champion<br/>on the same 30 days?}
  D -- yes --> E[build the BentoML image<br/>redeploy, alias @champion]
  D -. no .-> F[keep the champion]
```

| Responsibility | Tool | Why this tool |
|----------------|------|---------------|
| When and in which order | **Airflow** | schedule, assets, branches, params, history |
| Experiments, versions, which model is production | **MLflow** | runs, metrics, artifacts; registry with **aliases** (`@champion`) |
| Is the data or the model degrading | **Evidently** | statistical drift report, as HTML and as numbers |
| Serving the production model | **BentoML** | model store, typed HTTP API, one Docker image per model |

**Promotion in two places.** MLflow says *which* version is production, with the `@champion` alias.
BentoML holds *what is served*: an image built from that version. Moving the alias alone changes
nothing for the clients: a rollback means moving the alias back, then rebuilding and redeploying the image.

## What this lab simplifies (production checklist)

- **Promotion policy**: one metric on one 30-day window. In real life: several windows (backtesting),
  business KPIs, guardrails (no worse than X% on any segment), and sometimes a human approval.
- **Safe rollout**: we stop the old service and start the new one. In real life: shadow mode, canary or A/B,
  with automatic rollback.
- **Monitoring of served predictions**: we monitor the latest days of the dataset. In real life: log every
  request and its prediction, join with actuals when they arrive, and run Evidently on that log.
- **Drift detectors**: two fixed rules (a MAE threshold, a K-S test). They have blind spots, such as
  seasonality, and the comparison on the same window is what catches their mistakes.
- **Infrastructure**: one machine, Docker Compose. In real life: Kubernetes, managed databases and object
  storage, and a distributed Airflow executor (Celery or Kubernetes).
