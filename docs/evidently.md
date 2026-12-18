# Evidently in 5 minutes

## The problem it solves

A model is trained on yesterday's data and runs on today's. When the data changes, the model degrades
**silently**: no exception, no failed job, just worse forecasts. Monitoring must answer three questions:

| Question | Name | Needs ground truth? | In this lab |
|----------|------|---------------------|-------------|
| Do the inputs look different from what the model learned on? | **data drift** (covariate shift) | no | `temperature` and `consumption`, last 30 days vs the same days one year earlier |
| Does the target behave differently? | **target / concept drift** | yes (later) | `level`, `trend`, `noise` kinds |
| Is the model still accurate? | **model quality** | yes | MAE of the champion on the days it never saw |

## What Evidently is

An open-source Python library (Apache 2.0) that **compares a *current* dataset with a *reference*
dataset** and turns the comparison into metrics, tests and interactive reports.

```python
from evidently import Report
from evidently.presets import DataDriftPreset, RegressionPreset

report = Report([DataDriftPreset(), RegressionPreset()])
snapshot = report.run(current_data=current, reference_data=reference)
snapshot.save_html("drift_report.html")   # for humans
snapshot.dict()                           # for pipelines: thresholds, alerts, MLflow
```

- **Presets** bundle sensible metrics: `DataDriftPreset`, `DataSummaryPreset`, `RegressionPreset`,
  `ClassificationPreset`, and text/LLM evaluations.
- **Drift detection** picks a statistical test per column automatically. Here it is Kolmogorov–Smirnov for small
  numeric samples; for large samples it switches to Wasserstein distance, and chi-square / Jensen–Shannon for categorical columns. By default a
  column drifts if p < 0.05 (this lab: 0.001). The dataset drifts if at least 50% of columns drift. Every threshold can be changed.
- **Outputs**: HTML report, JSON or Python dict, and test suites (pass or fail conditions, handy in CI). The
  optional Evidently UI or Cloud stores snapshots over time as monitoring dashboards.

## Main value proposition

> **Turn "is my model still OK?" into a few lines of code that produce both a human-readable report
> and machine-readable numbers to act on.**

It is tool-agnostic (plain pandas in, HTML or JSON out). It slots into any orchestrator: here it runs in
the `drift-detector` service, called by the monitoring step of an Airflow DAG, and its HTML report is stored
in MLflow next to the metrics. It covers data quality, drift and model quality in one
consistent API, from notebook exploration to automated checks.

## Things to keep in mind

- **The reference window is a modelling choice.** For seasonal data, compare with the same season,
  not with the previous weeks. Otherwise seasonality looks like drift (Question 12 of the lab).
- **Statistical drift is not the same as business impact.** Tests on large samples flag tiny, harmless shifts;
  tests on small samples miss real ones. A heatwave is real data drift that barely hurts our MAE.
- **Ground truth arrives late.** Data drift is a *proxy* you can compute immediately. Model quality
  needs actuals, which for energy arrive the next day and for credit default take months.
- Time series add autocorrelation, which breaks the i.i.d. assumption behind KS-type tests. Treat
  p-values as a signal to investigate, not as proof.

## Alternatives

NannyML (performance estimation without labels), WhyLabs/whylogs (profiles at scale), Alibi Detect
(advanced detectors), and cloud-native monitors (SageMaker Model Monitor, Vertex AI Model Monitoring).
