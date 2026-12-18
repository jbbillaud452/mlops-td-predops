# Lab report — <your name>

For each section: **Observation** (facts, with their source: MLflow run id or model version, Evidently
report, Airflow task), **Interpretation**, **Decision**. Then answer the questions of the part.

## Part 0 — Setup

Q1.

Q2.

## Part 1 — Evaluation and experiment tracking

| run id | order | seasonal | MAE | RMSE | MAPE | AIC |
|---|---|---|---|---|---|---|
| | | | | | | |

Observation:

Interpretation:

Q3. Q4. Q5. Q6.

## Part 2 — Champion vs candidate

| training | champion MAE (same window) | candidate MAE (same window) | promoted? | registry version |
|---|---|---|---|---|
| | | | | |

Observation:

Interpretation:

Decision:

Q7. Q8. Q9. Q10.

## Part 3 — Drift

| monitoring run | champion MAE (unseen) | reference MAE | increase | data drift p-values | action |
|---|---|---|---|---|---|
| | | | | | |

Observation:

Interpretation:

Q11. Q12. Q13. Q14.

## Part 4 — Scenarios

| # | scenario | model drift | data drift | branch | promoted? | MAE of the champion afterwards |
|---|---|---|---|---|---|---|
| 1 | heatwave 0.2 | | | | | |
| 2 | noise 0.2 | | | | | |
| 3 | level 0.2 | | | | | |
| 4 | none, 120 days | | | | | |

### Scenario 1 — heatwave

Observation:

Interpretation:

Decision:

### Scenario 2 — noise

Observation:

Interpretation:

Decision:

### Scenario 3 — level

Observation:

Interpretation:

Decision:

### Scenario 4 — season change

Observation:

Interpretation:

Decision:

Q15. Q16. Q17. Q18.

Q19. My retraining rule:
