# PredOps — Energy consumption forecasting, MLOps lab

Forecast the daily peak of electricity consumption in France and keep the forecast reliable over time:
versioned data, scheduled retraining, model tracking, drift detection and automated deployment.

This branch is the student version of the lab. For now it contains **the bootstrap only**: it prepares the
data and the storage the rest of the lab builds on. The deployment stack (Airflow, MLflow, BentoML,
Evidently, monitoring) will be added to this branch later. The instructions are in [LAB.md](LAB.md).

## Requirements

- Docker with the compose plugin. On Windows, Docker Desktop with the WSL integration enabled, and the
  repository cloned inside WSL, not under `/mnt/c`.
- About 8 GB of RAM for Docker.
- Network access for the first start: the images and the data are downloaded.
- Git, and write access to this repository to push your branch.

## Start

```bash
git clone https://github.com/jbbillaud452/mlops-td-predops.git
cd mlops-td-predops
git switch -c ensta/<your-name>
./start.sh
```

`start.sh` pulls the images, then runs the bootstrap once (it is skipped on later runs):

1. a Git repository with DVC is created in the `predops_dvc_data` Docker volume, with a DVC remote on disk;
2. the daily consumption peak published by RTE is downloaded from ODRÉ (open data, Licence Ouverte 2.0) and
   versioned with DVC as `data/raw/energy.csv`;
3. the S3 buckets (`raw`, `dataset`, `preprocessed`, `mlflow-artifacts`) are created in RustFS, and the
   raw data is copied into `raw`.

No account or token is needed. The images are public: they are built by the maintainers' CI and published
to `ghcr.io/jbbillaud452/mlops-td-predops`. Nothing is built on your machine.

## Files

| Path | Role |
|------|------|
| `start.sh` | Entry point: configuration, image pull, bootstrap |
| `bootstrap/init.sh` | The bootstrap steps |
| `bootstrap/docker-compose.yml` | The containers used by the bootstrap: RustFS (S3), dataprep, DVC |
| `deploy/compose/.env.example` | Settings, copied to `deploy/compose/.env` on the first start |
| `.dvc/dvc_tracking_list.txt` | The paths DVC versions during the lab |

## Start again from scratch

```bash
docker volume rm predops_dvc_data predops_s3_data predops_logs_and_reports predops_airflow_vol
./start.sh
```

## Data

Daily peak of gross electricity consumption in France, with the daily average and reference
temperatures, from 2012: RTE, published on ODRÉ
([pic-journalier-consommation-brute](https://odre.opendatasoft.com/explore/dataset/pic-journalier-consommation-brute/)),
Licence Ouverte 2.0.
