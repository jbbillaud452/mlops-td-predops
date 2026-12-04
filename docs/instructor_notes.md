# Instructor notes

Numbers below are for the synthetic series (seed 42). They will change with the real dataset.

## Expected results

| Part | Run | Result |
|------|-----|--------|
| P1 | `--order 1,1,1` | MAE ≈ 45, MAPE ≈ 4.3 % |
| P1 | `--order 2,1,2 --seasonal 1,0,1,7` | MAE ≈ 32. The weekly cycle (weekend drop) is the main structure. |
| P3 | `none` | no drift, p(consumption) ≈ 0.27, MAE ≈ 28 |
| P3 | `level 0.2` | drift, p ≈ 1e-35, MAE ≈ 50 |
| P3 | `trend 0.2` | drift, p ≈ 1e-15, MAE ≈ 41 |
| P3 | `noise 0.2` | drift (borderline, p ≈ 0.03), MAE ≈ 42 |
| P3 | `heatwave 0.2` | drift on both columns, MAE ≈ 30 (almost unchanged) |
| P4 | `energy_ct` level, `2,1,2 × 1,0,1,7` | challenger MAE ≈ 18 vs champion ≈ 46: promoted |
| P4 | `energy_ct` trend, `1,1,1 × 0,0,0,0` | challenger usually loses: not promoted |

## Key answers

2. AIC measures in-sample fit with a penalty for complexity. MAE on the held-out month measures what we
   care about. Use the out-of-sample metric to choose, and AIC as a tie-breaker within a family.
3. Registering every run keeps lineage. Moving `@champion` must be a deliberate decision (P4).
4. Run: one training execution (params, metrics, artifacts). Model version: an immutable registered
   artifact. Alias: a movable pointer. Serving loads the alias.
6. `load` slices the raw frame, so the hash changes at `history`/`current`, then at `train_test`. Same content keeps the same hash.
7. Airflow 3 and MLflow/BentoML/Evidently pin conflicting versions. Isolation: venv, `@task.virtualenv`, Docker or K8s pod operators.
9. Other processes, C extensions, in-place mutation (the frame gets a `prediction` column but
   `with_predictions` returns `None`, so the lineage graph cannot link them), and the setprofile overhead.
10. Level and trend hurt. The heatwave barely does, because the ARIMA does not use temperature. Retrain on
    performance drift; treat data drift as an early warning.
11. Previous 60 days = autumn vs early winter: temperature and consumption differ by season, so the check raises a false drift alarm.
13. All of the regression part (MAE, error plots). Only data drift stays computable without actuals.
14. Overfitting to one window, a lucky month, leakage, metric not aligned with the business (peaks matter more), or a challenger trained on corrupted data.
15. Move `@champion` back in MLflow first (source of truth), then re-export to BentoML and `/reload`.
