import os
import logging
import httpx
import time

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

AIRFLOW_API_URL = os.getenv("AIRFLOW_API_URL", "http://airflow-apiserver:8080")
AIRFLOW_USERNAME = os.getenv("AIRFLOW_USERNAME", "airflow")
AIRFLOW_PASSWORD = os.getenv("AIRFLOW_PASSWORD", "airflow")

# --- Airflow token cache (simple, in-memory) ---
_airflow_token: Optional[str] = None
_airflow_token_exp: float = 0.0  # epoch seconds

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ✅ IMPORTANT: base URL, SANS /metrics
MODEL_SERVICE_URL = os.getenv("MODEL_SERVICE_URL", "http://model-serving:8002")

app = FastAPI(title="Energy Forecast API Gateway")

API_REQUEST_COUNT = Counter(
    "api_gateway_requests_total",
    "Nombre total de requêtes reçues par l'API Gateway",
    ["endpoint", "method"]
)
API_LATENCY = Histogram(
    "api_gateway_request_latency_seconds",
    "Latence des requêtes de l'API Gateway",
    ["endpoint", "method"]
)


class PredictRequest(BaseModel):
    horizon: int = Field(7, ge=1, le=365, description="Nombre de jours à prévoir")


class PredictResponse(BaseModel):
    horizon: int
    model: str
    dates: List[str]
    forecast: List[float]
    lower_95: List[float]
    upper_95: List[float]


@app.post("/predict", response_model=PredictResponse)
async def predict(request: PredictRequest):
    endpoint, method = "/predict", "POST"
    API_REQUEST_COUNT.labels(endpoint, method).inc()

    with API_LATENCY.labels(endpoint, method).time():
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{MODEL_SERVICE_URL}/predict",
                    json={"horizon": request.horizon},
                )
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail=f"model-serving error: {resp.text}")
            return resp.json()

        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=f"model-serving unreachable: {e}")


@app.get("/health")
async def health_check():
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{MODEL_SERVICE_URL}/healthz")
        model_ok = (r.status_code == 200)
    except Exception as e:
        return {"status": "degraded", "model": f"unhealthy: {e}"}

    return {"status": "healthy" if model_ok else "degraded", "model": "healthy" if model_ok else "unhealthy"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def get_airflow_token() -> str:
    """
    Récupère un JWT Airflow via /auth/token et le met en cache.
    On refresh un peu avant expiration pour éviter les edge cases.
    """
    global _airflow_token, _airflow_token_exp

    now = time.time()
    if _airflow_token and now < (_airflow_token_exp - 30):  # marge 30s
        return _airflow_token

    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{AIRFLOW_API_URL}/auth/token",
            json={"username": AIRFLOW_USERNAME, "password": AIRFLOW_PASSWORD},
        )

    if not (200 <= r.status_code < 300):
        raise HTTPException(status_code=502, detail=f"Airflow auth/token failed ({r.status_code})")

    data = r.json()
    # Airflow renvoie typiquement: {"access_token": "...", "token_type": "bearer", "expires_in": 3600}
    _airflow_token = data["access_token"]
    expires_in = float(data.get("expires_in", 3600))
    _airflow_token_exp = now + expires_in
    return _airflow_token


class PipelineRequest(BaseModel):
    conf: Dict[str, Any] = Field(default_factory=dict, description="Paramètres du DAG, ex. {\"drift_kind\": \"level\"}")


@app.post("/pipelines/{pipeline_name}")
async def trigger_pipeline(pipeline_name: str, request: Optional[PipelineRequest] = None):
    PIPELINE_TO_DAG_ID = {
        "backup": "energy_backup_pipeline",
        "enrich_dataset": "energy_enrich_dataset",
        "original_dataset": "energy_create_dataset",
        "train": "energy_train_model",
    }

    dag_id = PIPELINE_TO_DAG_ID.get(pipeline_name)
    if not dag_id:
        raise HTTPException(status_code=404, detail="Pipeline inconnu")

    endpoint, method = f"/pipelines/{pipeline_name}", "POST"
    API_REQUEST_COUNT.labels(endpoint, method).inc()

    dag_run_id = f"api__{pipeline_name}__{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"

    logical_date = datetime.now(timezone.utc).isoformat()

    payload = {
        "dag_run_id": dag_run_id,
        "logical_date": logical_date,
        "conf": request.conf if request else {},
    }

    token = await get_airflow_token()

    with API_LATENCY.labels(endpoint, method).time():
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url=f"{AIRFLOW_API_URL}/api/v2/dags/{dag_id}/dagRuns",
                    json=payload,
                    headers={"Authorization": f"Bearer {token}"},
                )

            if resp.status_code not in (200, 201):
                raise HTTPException(status_code=502, detail=f"Airflow error: {resp.text}")

            return {
                "status": "triggered",
                "pipeline": pipeline_name,
                "dag_id": dag_id,
                "dag_run_id": dag_run_id
            }

        except httpx.RequestError as e:
            raise HTTPException(status_code=502, detail=f"Airflow unreachable: {e}")


@app.get("/debug/routes")
def debug_routes():
    return [{"path": r.path, "name": r.name} for r in app.routes]
