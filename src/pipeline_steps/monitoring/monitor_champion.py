"""Surveille le champion en service et décide de l'action : retrain, alert ou ok.

- **Drift du modèle** : le champion prévoit les derniers jours qu'il n'a jamais vus (au plus N_TEST,
  après la date `data_end` de son run). Sa MAE est comparée à celle de sa propre fenêtre de test,
  enregistrée dans son run : une hausse de plus de MODEL_DRIFT_THRESHOLD est un drift du modèle.
- **Drift des données** : le drift-detector (Evidently, test K-S par colonne) compare les N_TEST derniers
  jours à la même période un an plus tôt.

Tout est logué dans un run de l'expérience MLflow `energy_monitoring`, rapport Evidently compris.
Dernière ligne de la sortie, lue par XCom dans le DAG energy_monitoring : retrain | alert | ok.

Variables d'environnement : DRIFT_DETECTOR_URL, MODEL_DRIFT_THRESHOLD (0.2), DATA_DRIFT_PVALUE (0.001).
"""
import os
from datetime import datetime, timezone

import mlflow
import pandas as pd
import requests
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient

from src.data_module import energy_data as data
from src.models_module import energy_forecaster as model
from src.pipeline_steps.register_champion import CHAMPION
from src.pipeline_steps.training.train_energy_model_with_drift import MODEL_NAME
from src.utils.common_utils import get_data_dir

EXPERIMENT = "energy_monitoring"
YEAR = 364  # 52 semaines : mêmes jours de la semaine
ACTIONS = ("retrain", "alert", "ok")


def decide_action(model_drift: bool, data_drift: bool) -> str:
    """Action à prendre au vu des deux détecteurs : "retrain", "alert" ou "ok"."""
    # TODO: Part 3 — return "retrain", "alert" or "ok".
    #   Retrain only when the model itself degrades. A data drift alone does not mean that the forecast
    #   got worse (this ARIMA does not use the temperature): it deserves an alert, not a retraining.
    raise NotImplementedError("TODO: Part 3")


def drift_windows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Les N_TEST derniers jours et la même fenêtre un an plus tôt.

    Comparer à la même saison évite de prendre l'hiver qui arrive pour un drift.
    """
    current = df.iloc[-data.N_TEST:]
    reference = df.reindex(current.index - pd.Timedelta(days=YEAR)).dropna()
    return (reference, current) if len(reference) == len(current) else None


def load_champion():
    """(version du registre, run MLflow, modèle) du champion ; None s'il n'y en a pas encore."""
    client = MlflowClient()
    try:
        version = client.get_model_version_by_alias(MODEL_NAME, CHAMPION)
    except MlflowException as e:
        if e.error_code != "RESOURCE_DOES_NOT_EXIST":
            raise
        return None
    return version, client.get_run(version.run_id), mlflow.statsmodels.load_model(f"models:/{MODEL_NAME}@{CHAMPION}")


def unseen_window(y: pd.Series, data_end: str) -> tuple[pd.Series, pd.Series]:
    """(observations antérieures, derniers jours postérieurs à data_end, N_TEST au plus)."""
    unseen = y[y.index > pd.Timestamp(data_end)].iloc[-data.N_TEST:]
    return y[y.index < unseen.index.min()] if len(unseen) else y, unseen


def model_drift(champion_model, champion_run, y: pd.Series, threshold: float) -> dict | None:
    """MAE du champion sur les jours inédits vs sur sa fenêtre de test ; None s'il n'y a rien de nouveau."""
    history, unseen = unseen_window(y, champion_run.data.params["data_end"])
    if unseen.empty:
        return None
    pred = model.forecast(champion_model, history, len(unseen))
    scores = model.metrics(unseen, pred)
    reference = champion_run.data.metrics["mae"]
    increase = (scores["mae"] - reference) / reference
    return {"unseen_days": len(unseen), "scores": scores, "reference_mae": reference,
            "mae_increase": increase, "drift": increase > threshold,
            "figure": model.plot(history, unseen, pred)}


def data_drift(df: pd.DataFrame, run_id: str) -> dict | None:
    """Drift des colonnes d'entrée d'après le drift-detector ; None sans un an d'historique."""
    windows = drift_windows(df.select_dtypes("number"))
    if windows is None:
        print("ℹ️  moins d'un an d'historique : pas de contrôle de drift des données")
        return None
    reference, current = windows
    url = os.getenv("DRIFT_DETECTOR_URL", "http://localhost:8003")
    # TODO: Part 3 — ask the drift-detector for a data drift report, and log it in MLflow.
    #   - POST {url}/log-data-drift with the query parameter p_value_threshold (env DATA_DRIFT_PVALUE,
    #     default 0.001) and the JSON body {"run_id", "timestamp", "reference", "current"}, where each
    #     window is {"dates": [...], "<column>": [...], ...} (see payload(); the API is at {url}/docs);
    #   - log in the active MLflow run: data_drift_detected (0/1), data_drift_share and one metric
    #     data_drift_pvalue_<column> per column;
    #   - download the Evidently HTML report (GET {url}/data-report/{run_id}) and log it as the
    #     artifact evidently/data_drift.html (mlflow.log_text).
    #   Return the JSON report of the drift-detector.
    raise NotImplementedError("TODO: Part 3")


def payload(frame: pd.DataFrame) -> dict:
    return {"dates": [str(d.date()) for d in frame.index]} | {c: frame[c].tolist() for c in frame}


def main() -> str:
    df = data.read_csv(get_data_dir() / data.PREPROCESSED_FILE)
    champion = load_champion()
    mlflow.set_experiment(EXPERIMENT)
    with mlflow.start_run(run_name=f"monitoring {df.index[-1].date()}") as run:
        mlflow.log_params({"data_end": str(df.index[-1].date()), "n_days": len(df)})
        if champion is None:
            print("🆕 aucun champion dans le registre : premier entraînement")
            mlflow.set_tags({"action": "retrain", "reason": "no champion"})
            return "retrain"

        version, champion_run, champion_model = champion
        mlflow.log_params({"champion_version": version.version, "champion_run_id": champion_run.info.run_id})
        md = model_drift(champion_model, champion_run, df[data.TARGET],
                         float(os.getenv("MODEL_DRIFT_THRESHOLD", "0.2")))
        if md is None:
            print("ℹ️  aucun jour que le champion n'ait déjà vu : rien à surveiller")
            mlflow.set_tags({"action": "ok", "reason": "no new data"})
            return "ok"
        mlflow.log_metrics({f"champion_unseen_{k}": v for k, v in md["scores"].items()}
                           | {"champion_reference_mae": md["reference_mae"], "mae_increase": md["mae_increase"],
                              "model_drift_detected": float(md["drift"]), "unseen_days": md["unseen_days"]})
        mlflow.log_figure(md["figure"], "eval/champion_unseen.png")

        try:
            dd = data_drift(df, run.info.run_id)
        except requests.RequestException as e:
            print(f"⚠️  drift-detector indisponible, pas de contrôle de drift des données : {e}")
            dd = None
        action = decide_action(md["drift"], bool(dd and dd["drift_detected"]))
        if action not in ACTIONS:
            raise ValueError(f"action inconnue : {action!r} (attendu : {', '.join(ACTIONS)})")
        mlflow.set_tag("action", action)

    print(f"📊 champion v{version.version} : MAE {md['scores']['mae']:.2f} sur {md['unseen_days']} jours inédits, "
          f"référence {md['reference_mae']:.2f} ({md['mae_increase']:+.0%}) ; drift du modèle "
          f"{'OUI' if md['drift'] else 'non'}, drift des données {'OUI' if dd and dd['drift_detected'] else 'non'}")
    return action


if __name__ == "__main__":
    # IMPORTANT : dernière ligne de la sortie, récupérée par XCom
    print(main(), flush=True)
