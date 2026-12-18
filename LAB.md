# Lab — Keeping a forecast good: evaluation, drift and retraining

**Duration:** 3 h. **Use case:** forecast the daily peak electricity consumption of France (RTE data, in GW),
and keep the forecast good when consumption behaviour changes.

The model is fixed: a seasonal ARIMA (2,0,1)×(1,1,1,7). The lab is about the machine learning decisions
around it, and the tools that make them repeatable:

| ML question | Where it is answered | Tool |
|---|---|---|
| How good is this model, and is it better than another one? | backtest on 30 unseen days, runs compared side by side | MLflow tracking |
| Which model is in production, and why that one? | champion vs candidate on the same window, registry and alias | MLflow registry |
| Has the world changed? Has the model degraded? | data drift vs model drift | Evidently, MLflow |
| Should we retrain? | a decision, taken by a pipeline, checked against what really happened | Airflow |

You do not write the pipelines from scratch: they are given, with a few holes. You complete a
`DockerOperator` and you give a branch its input. The ML code you write is short; most of the work is to
**run, observe, and explain**. Your explanations go in `REPORT.md` (see [Report](#report)).

The repository and the tools are presented in [docs/STRUCTURE.md](docs/STRUCTURE.md).

Every hole is marked `# TODO:` with its instructions. List them:

```bash
grep -rn "TODO:" src deploy/airflow/dags
```

| Service | URL |
|---|---|
| Airflow | http://localhost:8080 (airflow / airflow) |
| MLflow | http://localhost:5000 |
| Drift detector (and its API docs) | http://localhost:8003, http://localhost:8003/docs |
| Model serving | http://localhost:8002 |

Your `src/` is mounted into the containers that the DAGs start: a change is taken into account at the next
task run, no image to rebuild. Run the unit tests locally to check your code before running it in Airflow:

```bash
pip install -r requirements.txt
python -m pytest -q tests/test_branching.py tests/test_monitoring.py tests/test_model.py tests/test_tracking.py
```

They fail with `NotImplementedError` until you complete the matching part. Once your branch is pushed, you
can also run the same checks on GitHub, on demand: **Actions → lab-checks → Run workflow**, then pick your
branch. It runs the unit tests, loads your DAGs in Airflow, and checks that your deliverables are there.

---

## Part 0 — Setup and tour (15 min)

1. `./start.sh`, then open Airflow and MLflow.
2. Read the docstring of `src/data_module/energy_data.py`: raw series → dataset (what is known at a given
   date) → preprocessed series. The training always keeps the **last 30 days** as test set.
3. In Airflow, run **energy_create_dataset**. Open its **Graph** view, then the logs of a task. Find the
   **XCom** tab of a task: this is how a task hands a small value to the next one.

**Questions**
1. Why keep the last 30 days, and not 30 random days, as test set for a time series?
2. The dataset starts with the first 40 % of the series. What will the later 60 % be used for?

---

## Part 1 — Evaluating a model and tracking experiments (50 min)

### 1.1 Run the training in a container

Open `deploy/airflow/dags/dag_training_energy.py`. Each step runs in its own container (`DockerOperator`).
Complete `training_task()`: image, mounts, command and environment (see the TODO).

### 1.2 Track the run in MLflow

A run that is not tracked cannot be compared nor reproduced. Complete the MLflow block of
`src/pipeline_steps/training/train_energy_model_with_drift.py`: parameters, metrics, tags, training data,
figures and model. Check with `python -m pytest -q tests/test_tracking.py -k fully_tracked`.

### 1.3 Model search

Trigger **energy_train_model** at least four times with different orders (**Trigger** with params), for example:

| order | seasonal |
|---|---|
| 2,0,1 | 1,1,1,7 |
| 1,0,1 | 0,0,0,0 |
| 2,0,1 | 0,0,0,0 |
| 1,0,1 | 1,0,0,7 |

`train_model` must succeed. The tasks after it fail until Part 2: this is expected.

In MLflow (experiment **energy_forecast_arima**): select your runs, **Compare**, look at the parallel
coordinates plot of `order`, `seasonal_order`, `mae` and `aic`. Open `eval/forecast.png` and
`eval/residuals.png` of the best and the worst run. Look at the **Inputs** of a run: which data was it
trained on?

Then find the best run by code, the way a pipeline would:

```python
import mlflow
mlflow.set_tracking_uri("http://localhost:5000")
mlflow.search_runs(experiment_names=["energy_forecast_arima"], order_by=["metrics.mae ASC"],
                   max_results=3)[["run_id", "params.order", "params.seasonal_order", "metrics.mae", "metrics.aic"]]
```

**Questions**
3. Which configuration wins? Why does the weekly seasonality (`s=7`) matter so much on this series?
4. Is the run with the lowest AIC also the one with the lowest MAE? Which one would you use to choose a
   model, and why?
5. What do the residuals of the best run tell you that the MAE does not (bias, outliers, weekdays)?
6. Two runs have the same `data_version` tag. What can you conclude when you compare their MAE? And if the
   tags differ?

---

## Part 2 — Champion vs candidate (30 min)

Every training produces a candidate. Only one model is in production: the **champion**, an alias in the
MLflow registry.

### 2.1 Same window, then a rule

Read `decide()` in `src/pipeline_steps/model_promotion_decision.py`: the champion and the candidate are
scored on **the same last 30 days**. Complete `should_promote_model()`.

### 2.2 Give the branch its input

`model_comparison` prints `true` or `false` as its last line. The branch must read it:
- in `dag_training_energy.py`, make `model_comparison` push its output to XCom;
- in `deploy/airflow/dags/branching.py`, complete `branch_on_model_promotion()`.

### 2.3 Register the champion

Complete `register()` in `src/pipeline_steps/register_champion.py`: version, alias, tags.

Trigger **energy_train_model** with the default params. As there is no champion yet, it is promoted:
the model image is built and served. Then:
- in MLflow, **Models → energy_forecaster**: version 1, alias `champion`, its tags;
- `curl localhost:8002/metadata`: which MLflow run is served?

Trigger it again with a worse configuration (`1,0,1` / `0,0,0,0`). Read the `model_comparison` log and the
candidate's run: metrics `champion_*`, `same_window_*`, `promoted`.

### 2.4 Move the alias by hand

In the MLflow UI, register one of your Part 1 runs as a new version and move the `champion` alias onto it.
Call `/metadata` again. Then put the alias back on the version that is served.

**Questions**
7. Why not compare the `mae` that each run logged at training time?
8. Name two ways "lower MAE on the last 30 days" can promote a worse model.
9. After 2.4, which model is in production: the one MLflow says, or the one `/metadata` says? What would a
   rollback need, in this stack?
10. What is the difference between a run, a registered model version and an alias? Which one does
    monitoring load, and why?

---

## Part 3 — Data drift and model drift (45 min)

Read the docstring of `src/pipeline_steps/monitoring/monitor_champion.py`:
- **model drift**: the champion forecasts the days it never saw; its MAE is compared to the MAE it had on
  its own test window;
- **data drift**: the last 30 days against the same 30 days one year earlier, one Kolmogorov–Smirnov test
  per column, computed by Evidently in the drift detector.

### 3.1 Ask for a data drift report

Complete `data_drift()`: call the drift detector (its API is documented at http://localhost:8003/docs),
log the result and the Evidently report in MLflow.

### 3.2 Decide

Complete `decide_action()` in the same file, then `branch_on_monitoring()` in `branching.py`: the monitoring
prints `retrain`, `alert` or `ok`, and the branch triggers the training, raises an alert, or does nothing.

### 3.3 Run it

Unpause **energy_monitoring**, then trigger **energy_enrich_dataset** with `n_days=60`, `drift_kind=none`.
The preprocessing triggers the monitoring. In MLflow, experiment **energy_monitoring**: open the run, its
metrics, `eval/champion_unseen.png`, and the Evidently report `evidently/data_drift.html`.

**Questions**
11. Which branch was taken? Justify it from the metrics of the monitoring run. Look at the consumption in
    early February 2018 in `eval/champion_unseen.png`: was there no drift at all? Was the candidate promoted?
12. Why is the reference window the same days **one year earlier**, and not the 30 days just before?
    What would happen in November with the 30 days just before?
13. With 30 points per window, how small a shift can a K-S test detect? What does it mean for `p < 0.001`?
14. In production, you would not know the true consumption right away. Which of the two drifts could you
    still compute?

---

## Part 4 — Scenarios: was retraining the right call? (35 min)

Trigger **energy_enrich_dataset** for each scenario, **in this order**, and wait for the monitoring (and the
training, if triggered) to finish before the next one.

| # | Parameters | What it simulates |
|---|---|---|
| 1 | `drift_kind=heatwave`, `magnitude=0.2` | a warmer period: less heating |
| 2 | `drift_kind=noise`, `magnitude=0.2` | noisier meters or behaviours |
| 3 | `drift_kind=level`, `magnitude=0.2` | a sudden shift: a new industrial site |
| 4 | `drift_kind=none`, `n_days=120` | no drift, but the season changes |

The detectors are not the truth: they are rules, with blind spots. For each scenario, check what they say
against the data itself (the forecast plots, the season, the Evidently report).

For each one, fill a section of `REPORT.md`: which branch was taken, was the model retrained, was the
candidate promoted, and did it improve the forecast (MAE of the new champion on the next scenario)?

Use the MLflow charts: in **energy_monitoring**, plot `champion_unseen_mae` and `mae_increase` across your
runs; in **energy_forecast_arima**, compare `champion_mae` and `same_window_mae` of the triggered trainings.

**Questions**
15. Why does the heatwave barely matter to an ARIMA that does not use the temperature?
16. The noise triggered a retraining, but the candidate was not promoted. Could any retraining fix noise?
    Was the retraining useful?
17. The level shift was detected as a data drift, yet the champion's MAE went **down**. Compare the season
    of the champion's test window (its `data_end`) with the season of the unseen days. What does the model
    drift check really compare?
18. Scenario 4 has no simulated drift, yet the champion's MAE more than doubled and the candidate was
    promoted. Was it right? Compare with Part 3, where the candidate was not promoted.
19. Propose a better retraining rule than `decide_action` (reference window, metric, threshold), and say
    which scenario it would have handled better, with numbers.

---

## Part 5 — Wrap-up (5 min)

You work in **your own fork** of this repository (**Fork** button on GitHub, then clone your fork). Export
your MLflow runs (they are part of the assessment), then commit your code, `REPORT.md` and the export, and
push them to your fork:

```bash
python tools/export_mlflow.py          # writes evidence/mlflow_runs.json
git checkout -b lab
git add -A && git commit -m "lab: <your-name>" && git push -u origin lab
```

Then:
1. In your fork, open the **Actions** tab and enable workflows (once: GitHub disables them in forks), run
   **lab-checks** on the branch `lab`, and fix what it reports.
2. Open a **pull request** from your branch `lab` to `main` of the original repository, titled
   `Lab: <First name> <Last name>`. It is your submission: it will be graded, never merged. You can keep
   pushing to `lab` until the deadline: the pull request follows.

---

## Report

`REPORT.md` is the main deliverable. For each part and each scenario, write three short paragraphs:

- **Observation**: the facts, and **where you read them** (MLflow run or model version, Evidently report,
  Airflow task log or XCom). A claim without a source does not count.
- **Interpretation**: what the facts mean for the model.
- **Decision**: what you would do, and whether the pipeline did the same.

Answer the numbered questions in the matching sections. A template is given in `REPORT.md`.

**Assessment.** Your branch is assessed on three things:

| | Points | What |
|---|---|---|
| Code | 30 | the holes completed; the repository's tests and additional tests; your DAGs loaded by Airflow |
| MLflow traces | 20 | `evidence/mlflow_runs.json`: your runs of Parts 1 to 4, the registry, the monitoring runs |
| `REPORT.md` | 50 | your observations, interpretations and decisions, and your answers to the questions |

The report weighs the most: what is judged is your overall understanding of the problems (evaluating
and comparing models, data drift vs model drift, when to retrain, the limits of the detectors). A short,
sourced, well-argued answer is worth more than a long one.
