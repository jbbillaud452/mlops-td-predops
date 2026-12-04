# Lab — From an ARIMA notebook to a continuous-training loop

**Duration:** 1h30. **Level:** advanced. **Use case:** forecast the daily energy consumption of a
territory, keep the forecast good when consumption behaviour changes, and do it without a human in the loop.

You will build this, piece by piece:

```
 new data ──► drift check ──► retrain ──► champion vs challenger ──► promote ──► serve
 (Airflow)    (Evidently)     (ARIMA,     (MLflow registry)           (MLflow     (BentoML)
                               MLflow)                                 alias)
                    every step traced: which functions ran, which objects they produced
```

All commands run from the repository root. `lab` is a throw-away container with the ML stack:

```bash
docker compose up -d                                  # if not already running
docker compose run --rm lab python -m src.<module> [args]
```

> Windows PowerShell: use `curl.exe`, not `curl`. Or use the Swagger UI at http://localhost:3000.

---

## Part 0 — Setup and tour (10 min)

1. Check the three UIs: MLflow http://localhost:5050, Airflow http://localhost:8080, BentoML http://localhost:3000.
2. Read the docstring of `src/data.py`. It defines the timeline used everywhere:
   - **history**: the data available at first training;
   - **incoming**: the 60 days that arrive later, in "production", possibly drifted;
   - **current** = history + incoming. Training always uses `current()` and keeps its last 30 days as test set.
3. Run the data contract: `docker compose run --rm lab python -m src.data`.

---

## Part 1 — Forecasting and experiment tracking (20 min)

**Goal:** train an ARIMA forecaster and make every run reproducible and comparable with MLflow.

### 1.1 Baseline

```bash
docker compose run --rm lab python -m src.train            # ARIMA(1,1,1)
```

Read `src/train.py`, then find in MLflow (experiment **energy-forecast**):
- the parameters, the metrics (`mae`, `rmse`, `mape`, `aic`) and the `forecast.png` artifact;
- the model: **Models → energy_arima**, version 1, alias **@champion**.

### 1.2 Model search

Train at least three more configurations, for example:

```bash
docker compose run --rm lab python -m src.train --order 2,1,2
docker compose run --rm lab python -m src.train --order 1,1,1 --seasonal 1,0,1,7
docker compose run --rm lab python -m src.train --order 2,1,2 --seasonal 1,0,1,7
```

In MLflow, select the runs, click **Compare**, and plot `mae` against the parameters.

**Questions**
1. Which configuration wins? Why does `s=7` help so much on this series?
2. Is the run with the lowest AIC also the one with the lowest MAE? Which one would you trust to choose a model, and why?
3. Every run creates a new registered version, but `@champion` still points to v1. Why is that a good thing? (Read `bootstrap_champion`.)
4. What is the difference between a *run*, a *registered model version* and an *alias*? Which one would a serving system load?

---

## Part 2 — Orchestration with Airflow, and call tracing (25 min)

Read **[docs/airflow.md](docs/airflow.md)** first (5 min).

### 2.1 Run the training DAG

1. Read `dags/energy_training.py`: three `BashOperator` tasks, `check_data >> train >> trace_report`.
2. In Airflow, open **energy_training**, then **Trigger** with params `order=2,1,2` and `seasonal=1,0,1,7`.
3. Open the **Graph** view and follow the run. Open the logs of `train`: the end of the log is the call tree of the task.

### 2.2 Read the trace

Each DAG run writes `traces/energy_training__<run_id>.jsonl`. The `trace_report` task renders it as
`traces/energy_training__<run_id>.html`. Open that file in your browser.

- **Data lineage** graph: functions (rectangles) and the data objects they consumed or produced
  (cylinders). Two objects with the same `#hash` have the same content.
- **Call trees**: every function of `src/` that ran, in call order, with duration, argument
  fingerprints (type, shape, date range, mean, hash) and return-value fingerprint.

Read `src/tracer.py` (about 130 lines). It uses `sys.setprofile` to see every Python call and keeps
only the ones defined in `src/`.

**Questions**
5. Which function dominates the run time of `train`? Was that what you expected?
6. Follow the series from `data.synthetic` to `train.fit`. Where does its hash change, and why?
7. Each task runs `/opt/lab-venv/bin/python`, not Airflow's own Python. Why? (See the `Dockerfile`.)
8. Tasks pass data through files (`data/`, MLflow), not through XCom. What are the pros and cons?
9. What can't this tracer see? Consider other processes, in-place mutation (look at
   `drift.with_predictions`, which returns `None`), and the cost of `sys.setprofile`.

### 2.3 Exercise: fan-out

Change `energy_training` so that it trains **two configurations in parallel** after `check_data`
(`check >> [train_a, train_b] >> report`). Save the file. Airflow picks it up within about 10 s. Trigger it, then
check that the two runs appear in MLflow and in the same trace page.

---

## Part 3 — Drift simulation and evaluation with Evidently (20 min)

Read **[docs/evidently.md](docs/evidently.md)** first (5 min).

### 3.1 No drift first

```bash
docker compose run --rm lab python -m src.drift simulate --kind none
docker compose run --rm lab python -m src.drift detect
```

Open `reports/drift_report.html` (Evidently's report). Each check is also logged in the MLflow experiment **energy-monitoring**.

### 3.2 Drift catalogue

For each kind, run `simulate --kind <kind> --magnitude 0.2` and then `detect`, and fill in this table:

| kind | what it simulates | drift detected? | p-value consumption | p-value temperature | MAE current |
|------|-------------------|-----------------|---------------------|---------------------|-------------|
| none | nothing changes | | | | |
| level | sudden shift (a new industrial site) | | | | |
| trend | gradual rise (heat pumps) | | | | |
| noise | noisier meters | | | | |
| heatwave | covariate shift: warmer, so less heating | | | | |

**Questions**
10. Which drifts hurt the model (MAE) and which don't? Is "data drift detected" a good retraining trigger on its own?
11. The reference window is **the same 60 days one year earlier**, not the 60 days just before.
    Change it in `detect` to `data.history().iloc[-len(cur):]`, rerun `--kind none`, and explain the result. Then revert.
12. What is the smallest `level` magnitude that gets detected (try 0.01, 0.02, 0.05)? How does
    the window size (60 points) affect a Kolmogorov–Smirnov test?
13. In production you would not have the true consumption immediately. Which part of this report would you lose?

---

## Part 4 — Continuous training and promotion with BentoML (15 min)

Read **[docs/cicdct.md](docs/cicdct.md)** first (3 min).

### 4.1 Serve the champion

```bash
docker compose run --rm lab python -m src.promote     # latest version vs @champion, then ships @champion to BentoML
curl -X POST localhost:3000/forecast -H "Content-Type: application/json" -d '{"horizon": 7}'
```

Read `src/promote.py` and `src/service.py`. The MLflow registry decides **which** model is in
production (the `@champion` alias). The BentoML model store holds **what** is served. `/reload` swaps
the model without restarting the server.

### 4.2 Run the CT loop

Open **energy_ct** in Airflow and read `dags/energy_ct.py`.

1. Trigger with `drift_kind=level`. Follow ingest, detect_drift, retrain, promote and smoke_test.
   In MLflow, `@champion` moved and the old version is tagged `retired_by`. `/forecast` now returns the new tag.
2. Trigger with `drift_kind=none`: `detect_drift` exits with code 99, so it and everything downstream are **skipped**.
3. Trigger with `drift_kind=trend`, `order=1,1,1`, `seasonal=0,0,0,0`: does the challenger beat the champion? Read the `promote` log.

**Questions**
14. "Lower MAE on the last 30 days" is the promotion rule. Name two ways it can promote a worse model.
15. How would you **roll back** with this setup? Which component do you touch first: MLflow or BentoML?
16. What would you add before letting this loop run unattended in production (think: approval,
    shadow or canary traffic, monitoring of the served predictions, alerting)?
17. Map each file of this repository to a box of the CI/CD/CT diagram in `docs/cicdct.md`.

---

## Wrap-up

```bash
docker compose down
```
