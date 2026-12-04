# TD MLOps — Energy consumption prediction

A 1h30 hands-on lab for advanced students: build a small **CI / CD / CT** loop around a
time-series model, fully local, fully in Docker.

| Part | Topic | Tools | Time |
|------|-------|-------|------|
| 0 | Setup and tour | Docker Compose | 10 min |
| 1 | Forecasting and experiment tracking | statsmodels ARIMA, MLflow | 20 min |
| 2 | Orchestration and call tracing | Airflow 3, home-made tracer | 25 min |
| 3 | Drift simulation and evaluation | Evidently | 20 min |
| 4 | Continuous training and model promotion | Airflow, MLflow registry, BentoML | 15 min |

The student handout is **[LAB.md](LAB.md)**. Background reading:
[Airflow](docs/airflow.md) · [Evidently](docs/evidently.md) · [The CI/CD/CT loop](docs/cicdct.md).
Teachers: expected results and answers are in [docs/instructor_notes.md](docs/instructor_notes.md).

![CI/CD/CT loop](docs/cicdct_loop.svg)

## Before the lab (teacher and students): build once, ~10 min

The image is large (~2 GB: Airflow plus the ML stack), so build it **before** class, not during.

```bash
git clone <this repo> && cd TD_MLOps_Prediction
docker compose build        # pulls apache/airflow and installs the ML stack in a venv
docker compose up -d        # MLflow, Airflow, BentoML
```

Linux only: run `echo "AIRFLOW_UID=$(id -u)" > .env` first, so the containers can write to the repo folder.

| Service | URL | What for |
|---------|-----|----------|
| MLflow | http://localhost:5050 | experiments, model registry |
| Airflow | http://localhost:8080 | DAGs (no login in this local setup) |
| BentoML | http://localhost:3000 | the served model (Swagger UI) |

One-off commands run in the same image: `docker compose run --rm lab python -m src.train`.

## Repository layout

```
src/
  data.py        load data, synthetic fallback, drift simulation, data checks
  train.py       ARIMA fit, metrics, MLflow tracking and registry          (P1)
  tracer.py      traces every function call and object of a job            (P2)
  trace_view.py  renders a trace as HTML: lineage graph and call trees     (P2)
  drift.py       simulates new data, Evidently drift report                (P3)
  promote.py     champion vs challenger, MLflow alias, BentoML store       (P4)
  service.py     BentoML service: /forecast, /reload                       (P4)
dags/
  energy_training.py   check_data -> train -> trace_report
  energy_ct.py         ingest -> detect_drift -> retrain -> promote -> smoke_test -> trace_report
tests/test_lab.py      fast tests run by CI (.github/workflows/ci.yml)
```

Everything the stack writes stays in the repo folder and is git-ignored: `mlflow/` (tracking DB and
artifacts), `bentoml/` (model store), `traces/`, `reports/`, `data/incoming.csv`.

## Using the real dataset

Put it in `data/energy.csv` and set `DATE_COL` and `TARGET` at the top of `src/data.py`.
Hourly data is averaged per day. Until then, a synthetic daily series is used (3 years, trend,
weekly cycle, temperature effect). The `heatwave` drift needs a `temperature` column.

## Reset

```bash
docker compose down                                    # stop everything
rm -rf mlflow bentoml traces reports data/incoming.csv # forget all runs and models
```

## Design choices

- **One image, two Python environments.** Airflow and MLflow/BentoML/Evidently pin conflicting
  libraries. The ML stack lives in `/opt/lab-venv` and DAG tasks call it with a `BashOperator`.
  This is also a discussion point on Airflow's dependency management.
- **Airflow `standalone`** (SQLite, single container): the lightest Airflow 3 setup. It is not a production topology.
- **ARIMA from statsmodels**: no extra forecasting framework, and fits take about a second.
- Pinned to Airflow 3.3.2: newer images use zstd layers that Docker Engine < 23 cannot unpack.
