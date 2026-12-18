"""Tableau de bord : état des services, performance du modèle en service, démo de l'API sécurisée."""
import json
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="Energy Forecast MLOps", page_icon="⚡", layout="wide")

css = Path(__file__).parent / "assets" / "styles.css"
if css.exists():
    st.markdown(f"<style>{css.read_text()}</style>", unsafe_allow_html=True)

with st.sidebar:
    st.title("⚡ Energy MLOps")
    st.subheader("🔗 Services")
    for label, url in {
        "📊 MLflow": "http://localhost:5000",
        "⚙️ Airflow": "http://localhost:8080",
        "🎯 Drift Detector": "http://localhost:8003",
        "📈 Grafana": "http://localhost:3000",
        "🔍 Prometheus": "http://localhost:9090",
        "🪣 Console S3 (RustFS)": "http://localhost:9001/rustfs/console/",
        "🚀 API Gateway": "http://localhost:8000/docs",
    }.items():
        st.markdown(f"[{label}]({url})")

st.title("⚡ Prévision de consommation électrique")

# ---------- état des services ----------
st.header("📡 Statut des services")
SERVICES = {
    "MLflow": "http://mlflow-server:5000/health",
    "Airflow": "http://airflow-apiserver:8080/api/v2/version",
    "S3": "http://s3-storage:9000/health",
    "Drift Detector": "http://drift-detector:8003/health",
    "Prometheus": "http://prometheus:9090/-/healthy",
    "Grafana": "http://grafana:3000/api/health",
    "Model Serving": "http://model-serving:8002/healthz",
}
for col, (name, url) in zip(st.columns(len(SERVICES)), SERVICES.items()):
    try:
        ok = requests.get(url, timeout=2).status_code == 200
    except requests.RequestException:
        ok = False
    (col.success if ok else col.warning)(f"{'✅' if ok else '⚠️'} {name}")

# ---------- modèle en service ----------
st.header("📊 Modèle en service")
try:
    perf = requests.get("http://model-serving:8002/model_perf", timeout=2).json()
    meta = requests.get("http://model-serving:8002/metadata", timeout=2).json()
    cols = st.columns(4)
    cols[0].metric("MAE (GW)", f"{perf['mae']:.2f}")
    cols[1].metric("RMSE (GW)", f"{perf['rmse']:.2f}")
    cols[2].metric("MAPE", f"{perf['mape']:.2f} %")
    cols[3].metric("Données jusqu'au", meta["data_end"])
    st.caption(f"ARIMA{meta['order']} x {meta['seasonal']} · run MLflow `{meta['mlflow_run_id']}`")
except (requests.RequestException, KeyError, ValueError):
    st.info("Aucun modèle en service : lancez energy_create_dataset puis energy_train_model dans Airflow.")

# ---------- démo API / sécurité ----------
st.header("🧪 Démo API via le reverse proxy")
st.markdown("La même requête `/predict` avec deux tokens : `456` (utilisateur, accepté) et `100` (inconnu, refusé).")
api_url = st.text_input("URL de l'endpoint", value="http://reverse-proxy/predict")
horizon = st.slider("Horizon de prévision (jours)", 1, 90, 14)


def show_prediction(token: str) -> None:
    payload = {"horizon": horizon}
    st.code(f"curl -X POST http://localhost:8085/predict -H 'Content-Type: application/json' "
            f"-H 'token: {token}' -d '{json.dumps(payload)}'", language="bash")
    try:
        r = requests.post(api_url, json=payload, headers={"token": token}, timeout=30)
    except requests.RequestException as e:
        st.error(f"Erreur réseau : {e}")
        return
    if r.status_code != 200:
        st.warning(f"HTTP {r.status_code}")
        st.code(r.text)
        return
    st.success("HTTP 200")
    body = r.json()
    df = pd.DataFrame({"prévision": body["forecast"], "borne basse 95 %": body["lower_95"],
                       "borne haute 95 %": body["upper_95"]}, index=pd.to_datetime(body["dates"]))
    st.line_chart(df)


col_ok, col_ko = st.columns(2)
with col_ok:
    if st.button("🚀 Predict (token = 456)", type="primary", width="stretch"):
        show_prediction("456")
with col_ko:
    if st.button("🔒 Predict (token = 100)", width="stretch"):
        show_prediction("100")
