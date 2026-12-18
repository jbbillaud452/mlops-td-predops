"""Détection de drift avec Evidently, à chaque entraînement.

- drift du modèle (/log-evaluation) : l'évaluation du nouveau modèle est comparée à une référence
  (la première évaluation reçue, ou celle fixée par /reset-baseline) ;
- drift des données (/log-data-drift) : les derniers jours sont comparés à la même période un an plus
  tôt, colonne par colonne (test de Kolmogorov-Smirnov).
"""
import csv
import html
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import pandas as pd
from evidently import DataDefinition, Dataset, Regression, Report
from evidently.presets import DataDriftPreset, RegressionPreset
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Même volume que WORKDIR/evidently dans docker-compose (logs_and_reports)
ROOT = Path(os.getenv("WORKDIR", "/app")) / "evidently"
STORAGE_DIR = ROOT / "drift_reports"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
REFERENCE_PATH = STORAGE_DIR / "reference_data.csv"
HISTORY_PATH = STORAGE_DIR / "metrics_history.json"
DATA_HISTORY_PATH = STORAGE_DIR / "data_drift_history.json"
PREDICTION_LINEAGE_PATH = ROOT / "data" / "data_lineage_prediction" / "prediction_lineage.csv"
PREDICTION_LINEAGE_PATH.parent.mkdir(parents=True, exist_ok=True)

MODEL_SERVING_URL = os.getenv("MODEL_SERVING_URL", "http://model-serving:8002")

app = FastAPI(title="Energy Drift Detector",
              description="Détection de drift de performance avec Evidently AI", version="1.0.0")


class EvaluationData(BaseModel):
    """Évaluation d'un modèle sur sa période de test."""
    run_id: str = Field(..., pattern=r"^[\w-]+$", description="ID du run MLflow")
    timestamp: str
    dates: List[str]
    y_true: List[float]
    y_pred: List[float]
    metrics: Dict[str, float] = Field(..., description="mae, rmse, mape")


class DriftReport(BaseModel):
    drift_detected: bool
    current_mae: float
    reference_mae: float
    mae_increase: float = Field(..., description="Hausse relative de la MAE (0.2 = +20 %)")
    drift_threshold: float
    report_path: str
    run_id: str


class DataDriftRequest(BaseModel):
    """Colonnes numériques des deux fenêtres : {"dates": [...], "consumption": [...], ...}."""
    run_id: str = Field(..., pattern=r"^[\w-]+$", description="ID du run MLflow")
    timestamp: str
    reference: Dict[str, list]
    current: Dict[str, list]


class DataDriftReport(BaseModel):
    drift_detected: bool
    drifted_share: float = Field(..., description="Part des colonnes en drift")
    p_values: Dict[str, float]
    p_value_threshold: float
    report_path: str
    run_id: str


class PredictRequest(BaseModel):
    horizon: int = Field(7, ge=1, le=365)


def to_frame(e: EvaluationData) -> pd.DataFrame:
    return pd.DataFrame({"date": pd.to_datetime(e.dates), "target": e.y_true, "prediction": e.y_pred})


def load_history(path: Path = HISTORY_PATH) -> list:
    return json.loads(path.read_text()) if path.exists() else []


def generate_report(reference: pd.DataFrame, current: pd.DataFrame, run_id: str) -> str:
    definition = DataDefinition(timestamp="date", numerical_columns=["target", "prediction"],
                                regression=[Regression(target="target", prediction="prediction")])
    snapshot = Report([RegressionPreset()]).run(
        current_data=Dataset.from_pandas(current, data_definition=definition),
        reference_data=Dataset.from_pandas(reference, data_definition=definition))
    path = STORAGE_DIR / f"drift_report_{run_id}.html"
    snapshot.save_html(str(path))
    return str(path)


def detect_data_drift(r: DataDriftRequest, p_value_threshold: float) -> DataDriftReport:
    frames = [pd.DataFrame(w).assign(dates=lambda d: pd.to_datetime(d["dates"])) for w in (r.reference, r.current)]
    columns = [c for c in frames[1].columns if c != "dates"]
    definition = DataDefinition(timestamp="dates", numerical_columns=columns)
    reference, current = (Dataset.from_pandas(f, data_definition=definition) for f in frames)
    snapshot = Report([DataDriftPreset(threshold=p_value_threshold)]).run(current_data=current, reference_data=reference)
    path = STORAGE_DIR / f"data_drift_report_{r.run_id}.html"
    snapshot.save_html(str(path))

    share, drift_share, p_values, threshold = 0.0, 0.5, {}, p_value_threshold
    for m in snapshot.dict()["metrics"]:
        config = m["config"]
        if config["type"].endswith(":DriftedColumnsCount"):
            share, drift_share = m["value"]["share"], config["drift_share"]
        elif config["type"].endswith(":ValueDrift"):
            p_values[config["column"]], threshold = float(m["value"]), config["threshold"]
    detected = share >= drift_share  # règle d'Evidently : au moins la moitié des colonnes en drift
    (logger.warning if detected else logger.info)("drift des données=%s p-values %s", detected, p_values)
    return DataDriftReport(drift_detected=detected, drifted_share=share, p_values=p_values,
                           p_value_threshold=threshold, report_path=str(path), run_id=r.run_id)


def detect_performance_drift(e: EvaluationData, threshold: float) -> DriftReport:
    current, current_mae = to_frame(e), e.metrics["mae"]
    if not REFERENCE_PATH.exists():
        current.to_csv(REFERENCE_PATH, index=False)
        logger.info("première évaluation : référence définie (run %s)", e.run_id)
        return DriftReport(drift_detected=False, current_mae=current_mae, reference_mae=current_mae,
                           mae_increase=0.0, drift_threshold=threshold, report_path="N/A (baseline)",
                           run_id=e.run_id)

    reference = pd.read_csv(REFERENCE_PATH, parse_dates=["date"])
    reference_mae = float((reference["target"] - reference["prediction"]).abs().mean())
    increase = (current_mae - reference_mae) / max(reference_mae, 1e-9)
    detected = increase > threshold
    (logger.warning if detected else logger.info)(
        "drift=%s MAE %.1f -> %.1f (%+.1f%%)", detected, reference_mae, current_mae, increase * 100)
    return DriftReport(drift_detected=detected, current_mae=current_mae, reference_mae=reference_mae,
                       mae_increase=increase, drift_threshold=threshold,
                       report_path=generate_report(reference, current, e.run_id), run_id=e.run_id)


@app.get("/", response_class=HTMLResponse)
def home():
    rows, data_drift = "", {h["run_id"]: h for h in load_history(DATA_HISTORY_PATH)}
    for h in sorted(load_history(), key=lambda h: h["timestamp"], reverse=True):
        run_id = html.escape(h["run_id"])
        has_report = (STORAGE_DIR / f"drift_report_{h['run_id']}.html").exists()
        link = f'<a href="report/{run_id}">voir le rapport</a>' if has_report else "référence"
        drift = "⚠️ OUI" if h["drift_detected"] else "✅ NON"
        d = data_drift.get(h["run_id"])
        data_cell = "—" if d is None else (
            ("⚠️ " + html.escape(", ".join(c for c, p in d["p_values"].items() if p < d["p_value_threshold"]))
             if d["drift_detected"] else "✅ NON") + f' <a href="data-report/{run_id}">rapport</a>')
        rows += (f"<tr><td>{html.escape(h['timestamp'][:19])}</td><td><code>{run_id[:12]}</code></td>"
                 f"<td>{h['current_mae']:.1f}</td><td>{h['reference_mae']:.1f}</td>"
                 f"<td>{drift} ({h['mae_increase']:+.1%})</td><td>{link}</td><td>{data_cell}</td></tr>")
    rows = rows or '<tr><td colspan="7">Aucun rapport : lancez le DAG energy_train_model.</td></tr>'
    return f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Energy Drift Detector</title>
<style>body{{font:16px system-ui,sans-serif;max-width:1000px;margin:3rem auto;padding:0 1rem;color:#1d3557}}
table{{width:100%;border-collapse:collapse}}th,td{{text-align:left;padding:.6rem;border-bottom:1px solid #ddd}}</style>
<h1>Energy Drift Detector</h1>
<p>Performance de chaque modèle entraîné, comparée à la référence, et drift des données d'entrée
(30 derniers jours contre la même période un an plus tôt, test K-S, p &lt; 0.001). <a href="docs">API</a> · <a href="history">historique JSON</a></p>
<table><tr><th>Date</th><th>Run MLflow</th><th>MAE</th><th>MAE réf.</th><th>Drift modèle</th><th>Rapport</th><th>Drift données</th></tr>{rows}</table></html>"""


@app.get("/health")
def health():
    return {"status": "healthy", "reference_exists": REFERENCE_PATH.exists()}


@app.post("/log-evaluation", response_model=DriftReport)
def log_evaluation(evaluation: EvaluationData, drift_threshold: float = 0.2):
    """Enregistre une évaluation et la compare à la référence."""
    try:
        report = detect_performance_drift(evaluation, drift_threshold)
    except Exception as e:
        logger.exception("analyse de drift en échec")
        raise HTTPException(status_code=500, detail=f"Erreur de détection de drift : {e}")
    entry = report.model_dump() | {"timestamp": evaluation.timestamp, "metrics": evaluation.metrics}
    HISTORY_PATH.write_text(json.dumps(load_history() + [entry], indent=2))
    return report


@app.post("/log-data-drift", response_model=DataDriftReport)
def log_data_drift(request: DataDriftRequest, p_value_threshold: float = 0.001):
    """Compare les données récentes à la même période un an plus tôt.

    Seuil bas par défaut : à 0.05, la croissance d'une année sur l'autre de la série synthétique
    suffit à faire conclure au drift une fois sur quatre.
    """
    if set(request.reference) != set(request.current) or "dates" not in request.current:
        raise HTTPException(status_code=422, detail="reference et current doivent avoir les mêmes colonnes, dont dates")
    try:
        report = detect_data_drift(request, p_value_threshold)
    except Exception as e:
        logger.exception("analyse de drift des données en échec")
        raise HTTPException(status_code=500, detail=f"Erreur de détection de drift des données : {e}")
    entry = report.model_dump() | {"timestamp": request.timestamp}
    DATA_HISTORY_PATH.write_text(json.dumps(load_history(DATA_HISTORY_PATH) + [entry], indent=2))
    return report


@app.get("/data-report/{run_id}")
def get_data_report(run_id: str):
    path = STORAGE_DIR / f"data_drift_report_{run_id}.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Rapport de drift des données introuvable pour le run {run_id}")
    return FileResponse(path, media_type="text/html")


@app.get("/report/{run_id}")
def get_report(run_id: str):
    path = STORAGE_DIR / f"drift_report_{run_id}.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Rapport introuvable pour le run {run_id}")
    return FileResponse(path, media_type="text/html")


@app.get("/history")
def get_history():
    return {"history": load_history(), "data_drift": load_history(DATA_HISTORY_PATH)}


@app.post("/reset-baseline")
def reset_baseline(evaluation: EvaluationData):
    """Redéfinit la référence, par exemple après un changement durable de la consommation."""
    to_frame(evaluation).to_csv(REFERENCE_PATH, index=False)
    return {"status": "success", "message": f"Référence redéfinie avec le run {evaluation.run_id}"}


@app.post("/predict")
async def predict(request: PredictRequest):
    """Relaye la prévision au model-serving et en garde une trace (lineage)."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(f"{MODEL_SERVING_URL}/predict", json={"horizon": request.horizon})
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"model-serving injoignable : {e}")
    if r.status_code != 200:
        raise HTTPException(status_code=502, detail="Erreur lors de l'appel au model-serving")
    result = r.json()
    row = {"lineage_id": str(uuid.uuid4()), "timestamp": datetime.now(timezone.utc).isoformat(),
           "model_version": result["model"], "horizon": request.horizon,
           "forecast": json.dumps(dict(zip(result["dates"], result["forecast"])))}
    is_new = not PREDICTION_LINEAGE_PATH.exists()
    with PREDICTION_LINEAGE_PATH.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        if is_new:
            writer.writeheader()
        writer.writerow(row)
    return result | {"lineage_id": row["lineage_id"]}
