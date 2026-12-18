# PredOps — Energy consumption forecasting, MLOps stack

Daily electricity consumption forecasting (seasonal ARIMA) on the same MLOps architecture as
Rakuten-DS: Airflow orchestrates one container per step and retrains every week, MLflow tracks the runs and
keeps the best model under the `champion` alias, Evidently watches for model and data drift, and BentoML
builds and serves the promoted model as a Docker image. GitHub Actions runs the CI.

> The lab itself is in [LAB.md](LAB.md); the repository and its tools are described in [docs/STRUCTURE.md](docs/STRUCTURE.md).

![The CI/CD/CT loop of this lab](docs/cicdct_loop.svg)

## Start

Requirements: Docker with the compose plugin, network access for the first start (images and data are
downloaded), and memory: the stack alone uses about 5.5 GB and each training adds 1 to 1.5 GB, so give
Docker **10 GB or more**. With 8 GB, it works only if nothing else runs, and the tasks fail at random
(lost connections) as soon as the machine swaps. On Windows (WSL 2), set `memory=10GB` or more in
`%USERPROFILE%\.wslconfig`, then `wsl --shutdown`.

Linux and macOS work directly. On Windows, clone and run the repository **inside WSL** (Ubuntu terminal,
not `C:\`): the scripts are in bash and the code is mounted into the containers by its Linux path. The
images are built for `amd64`: on an Apple Silicon Mac, Docker Desktop runs them in emulation, slower.

```bash
./start.sh            # pulls the images, initialises volumes on first run, starts everything
./start.sh --build    # maintainers: builds every image from the sources instead
```

The images come from the repository's container registry (`IMAGE_REPO`, ghcr.io): the maintainers publish
them, matching the version you cloned. Nothing to build on your side.

Then, in Airflow, unpause **energy_monitoring** (paused at creation, for the lab) and run
**energy_create_dataset**: it triggers **energy_monitoring**, which finds no champion and triggers
**energy_train_model**, which builds the model image and starts `model-serving`. To retrain every week, unpause **energy_weekly_ingest** (paused at
creation, since it needs the dataset).

| Service | URL | Login |
|---------|-----|-------|
| Streamlit dashboard | http://localhost:8501 | |
| Airflow | http://localhost:8080 | airflow / airflow |
| MLflow | http://localhost:5000 | |
| S3 console (RustFS) | http://localhost:9001/rustfs/console/ | `S3_ACCESS_KEY` / `S3_SECRET_KEY` in `deploy/compose/.env` |
| Drift detector | http://localhost:8003 | |
| Grafana / Prometheus | http://localhost:3000 / http://localhost:9090 | |
| API gateway | http://localhost:8000/docs | |
| Model serving | http://localhost:8002 | |
| Secured entry point | http://localhost:8085 | header `token`: 456 (user), 123 (admin) |

To start over from a clean stack, `./reset.sh` erases everything the pipelines produced (MLflow runs and
models, S3 buckets, Airflow history, DVC repository, model images) and keeps the code, `REPORT.md` and
`evidence/`. Then run `./start.sh` again.

The ports are the same as Rakuten-DS, so the two stacks cannot run at the same time. Their volumes,
containers and network have different names, so their data never mixes.

## DAGs

| DAG | Steps |
|-----|-------|
| `energy_create_dataset` | raw → dataset (the first 40 % of the series) → preprocessing |
| `energy_weekly_ingest` | `@weekly`: append the next 7 days from raw → preprocessing |
| `energy_enrich_dataset` | append the next `n_days` (60) from raw → preprocessing. `drift_kind` simulates a drift: `level`, `trend`, `noise`, `heatwave` |
| `energy_monitoring` | evaluate the champion on the days it never saw (model drift) and ask the drift detector about the data (data drift) → `retrain` (triggers `energy_train_model`), `alert` or `ok` |
| `energy_train_model` | lineage → train → compare with the champion → build, redeploy and register as `champion`, or keep |
| `energy_backup_pipeline` | S3 buckets, reports and databases → `dvc add`, git commit, `dvc push` |

Every preprocessing step emits the `preprocessed` asset, which triggers `energy_monitoring`: after a
creation, an enrichment, or each weekly ingestion. Training only runs when monitoring asks for it, or by hand.

The new model is promoted if its MAE does not regress and its RMSE and MAPE stay within 2 %. Both
models are scored on **the same last 30 days**: metrics logged by two runs are not comparable once the data has changed.
These scores are logged in the candidate's run (`champion_*`, `same_window_*`, `promoted`). A promoted model
becomes a version of `energy_forecaster` in the MLflow registry, with the `champion` alias.

Drift, at each monitoring run (logged in the MLflow experiment `energy_monitoring`, Evidently report included):
- **model**: the champion's MAE on the last days it never saw (30 at most) against its MAE on its own test
  window, from its run. More than +20 % (`model_drift_threshold`) is a model drift;
- **data**: the last 30 days against the same 30 days one year earlier (364 days, same weekdays), each
  numeric column with a Kolmogorov-Smirnov test at p < 0.001 (Evidently `DataDriftPreset`): at 0.05, the
  year-on-year growth of the synthetic series alone flags a drift one time in four. Comparing the same season
  keeps winter from looking like a drift. Logged in MLflow as `data_drift_*`.

DAGs can also be triggered through the gateway:

```bash
curl -X POST localhost:8000/pipelines/enrich_dataset -H 'Content-Type: application/json' \
     -d '{"conf": {"drift_kind": "level", "magnitude": 0.2}}'
curl -X POST localhost:8085/predict -H 'token: 456' -H 'Content-Type: application/json' -d '{"horizon": 7}'
```

## Layout

```
start.sh                 entry point
bootstrap/               first-run initialisation of the volumes (Git + DVC raw data, buckets)
deploy/
  compose/               docker-compose.yml, .env.example (start.sh creates .env)
  airflow/dags/          the five DAGs, shared tasks in common_task.py
  monitoring/            Prometheus, Grafana
  streamlit/             dashboard
docker/                  one folder per image, docker-images-build.sh
src/
  data_module/           series: synthetic data, splits, drift simulation, data contract
  models_module/         ARIMA: fit, forecast, metrics
  pipeline_steps/        scripts run by the DAG containers
  model_serving/         BentoML service and its build
  utils/                 S3 sync, DVC lineage
tests/
```

## Data

The default series is real: the **daily peak of gross electricity consumption in France** (RTE, published
by [ODRÉ](https://odre.opendatasoft.com/explore/dataset/pic-journalier-consommation-brute/) under the
Licence Ouverte 2.0, also on data.gouv.fr), in GW, with the national mean temperature. The bootstrap
downloads it all, from 2012 (about 5,400 days). It contains real drifts: Covid in 2020, energy sobriety from 2022.

To use another series, put it in `data/energy.csv` **before the first start** (hourly or daily, at least two
and a half years) and set `DATE_COL` and `TARGET` in `src/data_module/energy_data.py`. Without network
access, the bootstrap falls back to a synthetic series of the same shape.

The model is fixed for the lab: a seasonal ARIMA (2,0,1)×(1,1,1,7), chosen by backtesting on this series
(MAE about 4 % over 30 days, no convergence failure). The lab is about everything around it.

The bootstrap versions the raw series in a Git + DVC repository inside the `predops_dvc_data` volume, with
a DVC remote on disk: no account is needed. As in Rakuten-DS, `energy_create_dataset` keeps the first 40 %
of the series (`INITIAL_SHARE`, 2012 to mid-2017 for RTE) as the initial dataset, split into train and test
by the training step. The rest is revealed by the enrichment and the weekly ingestion, through Covid (2020)
and the energy sobriety (from 2022). Backups stay in the Docker volumes; your code goes to your fork, and
you submit it with a pull request.

## Development

```bash
pip install -r requirements.txt && python -m pytest -q
# src/ is bind-mounted into the trainer and dataprep containers (PROJECT_DIR): no rebuild after a change.
# The images embed src/ at build time, for production.
```

## Stop and reset

```bash
cd deploy/compose && docker compose --profile serving down
# Erase all data, runs and models:
docker volume rm predops_{pgdata,s3_data,dvc_data,logs_and_reports,airflow_vol}
docker image rm jbbillaud/predops:energy-model-latest
```
