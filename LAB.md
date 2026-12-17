# Lab — Energy consumption forecasting: a continuous-training pipeline

**Duration:** 3 h. **Level:** advanced.

**Use case:** RTE publishes every day the peak of electricity consumption in France. A seasonal ARIMA
model forecasts it. The model is given and does not change during the lab: the work is everything around
it. That means versioning the data, retraining on a schedule, tracking and comparing the models, detecting
drift, and deploying the best model without a human in the loop.

```
 raw data ──► dataset ──► preprocessing ──► training ──► champion vs candidate ──► build + serve
 (DVC, S3)    (DVC, S3)                     (MLflow)     (same evaluation window)   (BentoML)
                 ▲                              │
   weekly ingestion (Airflow)          model and data drift (Evidently)
```

The lab is released in parts. This version contains **Part 0** only. The next parts (orchestration with
Airflow, tracking with MLflow, drift, CI with GitHub Actions) will be added to `main`: you will pull them
into your branch.

---

## Part 0 — Setup and bootstrap (30 min)

### 0.1 Your branch

Everyone works in the same repository, each on their own branch. Do not push to `main`.

```bash
git clone https://github.com/jbbillaud452/mlops-td-predops.git
cd mlops-td-predops
git switch -c ensta/<your-name>        # e.g. ensta/marie-dupont
git push -u origin ensta/<your-name>
```

### 0.2 Run the bootstrap

```bash
./start.sh
```

The first run takes a few minutes. It:

1. creates `deploy/compose/.env` from `deploy/compose/.env.example`;
2. pulls the `dataprep` and `dvc` images from `ghcr.io/jbbillaud452/mlops-td-predops`;
3. runs `bootstrap/init.sh`, which fills the Docker volumes the rest of the lab uses.

Read `bootstrap/init.sh` while it runs, and answer these questions:

- Which containers does the bootstrap start, and which ones are still running at the end?
- Where does the raw data come from? What happens without network access?
- Which Git branch does the bootstrap commit to, and in which repository? (Hint: it is not your clone.)

### 0.3 What the bootstrap produced

The data lives in Docker volumes, not in your clone:

```bash
docker volume ls | grep predops
```

| Volume | Content |
|--------|---------|
| `predops_dvc_data` | A Git + DVC repository (`mlops-td-predops/`) and its DVC remote on disk (`dvc-remote/`) |
| `predops_s3_data` | The RustFS (S3) buckets: `raw`, `dataset`, `preprocessed`, `mlflow-artifacts` |
| `predops_logs_and_reports` | Pipeline logs and drift reports, empty for now |
| `predops_airflow_vol` | Airflow files, empty for now |

Open a shell in that repository with the `dvc` image:

```bash
docker run --rm -it --user "$(id -u)" \
  -v predops_dvc_data:/app/dvc_data -w /app/dvc_data/mlops-td-predops \
  ghcr.io/jbbillaud452/mlops-td-predops:dvc-latest sh
```

Then, inside the container:

```bash
git log --oneline -3          # the bootstrap commit
cat data/raw/energy.csv.dvc   # what Git versions: a hash, a size and a path, not the data
dvc remote list               # where DVC stores the data
dvc status -c                 # is the remote in sync with the local cache?
head -3 data/raw/energy.csv   # date, consumption (GW), temperature (°C)
exit
```

Questions:

- Git versions `energy.csv.dvc`, and DVC stores `energy.csv`. Why split it this way? What would
  `git checkout` of an older commit followed by `dvc checkout` give you?
- `dvc_tracking_list.txt` lists the paths DVC will version during the lab. What are `dataset`,
  `preprocessed` and `mlflow-artifacts` going to contain?
- The series runs from 2012 to today. The pipeline starts with **only the first 40 %** of it, and adds the
  rest week by week. Why simulate the arrival of new data instead of training on everything?

### 0.4 Start again

The bootstrap only runs once: `start.sh` skips it when the volumes are already initialised. To start
again from scratch:

```bash
docker volume rm predops_dvc_data predops_s3_data predops_logs_and_reports predops_airflow_vol
./start.sh
```

---

## Next parts

Coming soon on `main`. To get them into your branch:

```bash
git pull origin main
```
