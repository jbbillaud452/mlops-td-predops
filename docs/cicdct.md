# The CI / CD / CT loop

![CI/CD/CT loop](cicdct_loop.svg)

A classic application changes only when its **code** changes. An ML system also changes when the
**data** changes, so it needs a third loop:

| Loop | Triggered by | Question it answers | Artifact it produces | In this lab |
|------|--------------|---------------------|----------------------|-------------|
| **CI**, Continuous Integration | a code change (push or PR) | Is the code correct? Does it build? | a tested, versioned image | `.github/workflows/ci.yml`, `tests/`, `Dockerfile` |
| **CD**, Continuous Delivery | a new image or pipeline version | Is the *pipeline* and the *service* deployed and alive? | running Airflow DAGs and a serving endpoint | `docker-compose.yml`, `dags/`, `smoke_test` |
| **CT**, Continuous Training | new data, a schedule, or a drift alert | Is the *model* still good? If not, is a retrained one better? | a new model version, promoted or not | `dags/energy_ct.py` → `src/drift.py`, `train.py`, `promote.py` |

Google's MLOps maturity levels describe the same progression. **Level 0**: manual notebooks
(Part 1 alone). **Level 1**: automated CT pipeline (Parts 2–4). **Level 2**: the pipeline itself
goes through CI/CD (the whole diagram).

## Two things are deployed, not one

1. **The training pipeline** (DAG code and image), through CI then CD. It changes rarely and is reviewed by humans.
2. **The model**, through CT. It changes often and the decision is automated by a policy (champion vs challenger).

Confusing the two is the classic mistake: you don't open a pull request for each retrained model,
and you don't let a pipeline retrain itself into new code.

## The CT DAG step by step

```mermaid
flowchart LR
  A[ingest_new_data] --> B{detect_drift<br/>Evidently}
  B -- "drift (exit 0)" --> C[retrain<br/>ARIMA → MLflow v N+1]
  B -. "no drift (exit 99): the rest is skipped" .-> G
  C --> D{promote<br/>challenger beats champion?}
  D -- yes --> E[move @champion alias<br/>save to BentoML store<br/>POST /reload]
  D -. "no: keep champion" .-> F
  E --> F[smoke_test<br/>POST /forecast]
  F --> G[trace_report]
```

| Responsibility | Tool | Why this tool |
|----------------|------|---------------|
| When and in which order | **Airflow** | schedule, retries, history, params, skip logic |
| What happened inside each task | **src/tracer.py** | call tree and object lineage per run (a mini Kubeflow lineage) |
| Experiments, versions, which model is production | **MLflow** | runs, metrics, artifacts; registry with **aliases** (`@champion`) |
| Is the data or the model degrading | **Evidently** | statistical drift and regression-quality report, as HTML and as numbers |
| Serving the production model | **BentoML** | model store with tags and labels, typed HTTP API, `/reload` without downtime |

**Promotion in two steps.** MLflow decides *which* version is production by moving the
`@champion` alias. BentoML holds *what is served*, a copy in its model store labelled with the
MLflow version. Rollback means moving the alias back, then re-exporting to BentoML.

## What this lab simplifies (production checklist)

- **Promotion policy**: one metric on one 30-day window. In real life: several windows (backtesting),
  business KPIs, guardrails (no worse than X% on any segment), and sometimes a human approval.
- **Safe rollout**: we swap the model in place. In real life: shadow mode, canary or A/B, with automatic rollback.
- **Serving artifact**: we reload a model in a running service. In real life: `bentoml build` produces a
  versioned **Bento**, `bentoml containerize` turns it into an image, and that image goes through CD.
- **Monitoring of served predictions**: we monitor the incoming batch. In real life: log every
  request and its prediction, join with actuals when they arrive, and run Evidently on that log.
- **Infrastructure**: SQLite and one container per tool. In real life: Postgres, object storage for
  artifacts, and a distributed Airflow executor (Celery or Kubernetes).
