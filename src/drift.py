"""P3 — simulate a new batch of production data, then measure drift with Evidently.

    python -m src.drift simulate --kind level --magnitude 0.2   # kinds: none level trend noise heatwave
    python -m src.drift detect                                  # -> reports/drift_report.html
"""
import argparse
import json
import sys

import mlflow
import pandas as pd
from evidently import DataDefinition, Dataset, Regression, Report
from evidently.presets import DataDriftPreset, RegressionPreset

from src import data, train
from src.tracer import trace

REPORTS = data.ROOT / "reports"
YEAR = pd.Timedelta(days=364)
NO_DRIFT_EXIT = 99  # Airflow BashOperator(skip_on_exit_code=99) turns this into "skipped"


def with_predictions(ref: pd.DataFrame, cur: pd.DataFrame, champion) -> None:
    """Add the champion's one-step-ahead predictions, so Evidently can also judge model quality."""
    pred = champion.apply(data.current()[data.TARGET]).predict(start=ref.index[0], end=cur.index[-1])
    ref["prediction"], cur["prediction"] = pred[ref.index], pred[cur.index]


def evidently_report(ref: pd.DataFrame, cur: pd.DataFrame):
    features = [c for c in cur.columns if c != "prediction"]
    has_pred = "prediction" in cur.columns
    definition = DataDefinition(
        timestamp=data.DATE_COL, numerical_columns=list(cur.columns),
        regression=[Regression(target=data.TARGET, prediction="prediction")] if has_pred else None)
    metrics = [DataDriftPreset(columns=features)] + ([RegressionPreset()] if has_pred else [])
    to_ds = lambda df: Dataset.from_pandas(df.reset_index(), data_definition=definition)
    return Report(metrics).run(current_data=to_ds(cur), reference_data=to_ds(ref))


def summarize(snapshot) -> dict:
    """Pull the few numbers we act on out of the Evidently snapshot."""
    out = {}
    for m in snapshot.dict()["metrics"]:
        name, value = m["metric_name"], m["value"]
        if name.startswith("DriftedColumnsCount"):
            out["drift_share"] = value["share"]
        elif name.startswith("ValueDrift"):
            out[f"p_value_{m['config']['column']}"] = value
        elif name.startswith("MAE("):
            out["mae_current"] = value["mean"]
    out["drift"] = out["drift_share"] >= 0.5  # same rule as Evidently's dataset-drift flag
    return out


def detect(gate: bool = False) -> dict:
    cur = data.incoming()
    if cur is None:
        sys.exit("no incoming data: run `python -m src.drift simulate` first")
    # Reference = the same 60 days one year earlier (364 d keeps weekdays aligned). Comparing
    # with the 60 days just before would flag winter-vs-autumn seasonality as "drift".
    ref = data.history().loc[cur.index[0] - YEAR: cur.index[-1] - YEAR].copy()
    champion = train.load()
    if champion is not None:
        with_predictions(ref, cur, champion)
    snapshot = evidently_report(ref, cur)
    result = summarize(snapshot)

    REPORTS.mkdir(exist_ok=True)
    html = REPORTS / "drift_report.html"
    snapshot.save_html(str(html))
    (REPORTS / "drift.json").write_text(json.dumps(result, indent=2))
    mlflow.set_experiment("energy-monitoring")
    with mlflow.start_run(run_name="drift-check"):
        mlflow.log_metrics({k: float(v) for k, v in result.items()})
        mlflow.log_artifact(str(html))
    print(json.dumps(result, indent=2), f"\nreport: {html}")
    if gate and not result["drift"]:
        sys.exit(NO_DRIFT_EXIT)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate")
    s.add_argument("--kind", default="level", choices=["none", "level", "trend", "noise", "heatwave"])
    s.add_argument("--magnitude", type=float, default=0.2)
    d = sub.add_parser("detect")
    d.add_argument("--gate", action="store_true", help=f"exit {NO_DRIFT_EXIT} when there is no drift")
    a = p.parse_args()
    with trace(f"drift-{a.cmd}"):
        if a.cmd == "simulate":
            data.simulate_incoming(a.kind, a.magnitude)
        else:
            detect(a.gate)
