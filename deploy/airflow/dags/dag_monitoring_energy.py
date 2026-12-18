"""Surveille le champion à chaque nouveau prétraitement et décide : réentraîner, alerter ou ne rien faire.

monitor_champion évalue le champion sur les jours qu'il n'a jamais vus (drift du modèle) et demande au
drift-detector un rapport Evidently sur les données (drift des données). Tout est logué dans l'expérience
MLflow energy_monitoring. Sa dernière ligne (retrain | alert | ok) choisit la branche :

- retrain : déclenche energy_train_model, qui entraîne un candidat et ne le promeut que s'il bat le champion ;
- alert   : drift des données sans dégradation du modèle, on prévient sans réentraîner ;
- ok      : rien à faire.

Déclenché par l'asset PREPROCESSED : après une création, un enrichissement ou une ingestion hebdomadaire.
En pause à la création : l'activer dans l'UI.
"""
from airflow.providers.docker.operators.docker import DockerOperator
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.empty import EmptyOperator
from airflow.providers.standard.operators.python import BranchPythonOperator
from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.sdk import Param, dag

from branching import ALERT, NO_ACTION, RETRAIN, branch_on_monitoring
from common_task import (DEFAULT_ARGS, PREPROCESSED, TAGS, airflow_mount, docker_common_args, image, src_mount,
                         start_pipeline_task)


def monitor_task():
    args = docker_common_args()
    args["environment"] |= {
        "DRIFT_DETECTOR_URL": "http://drift-detector:8003",
        "MODEL_DRIFT_THRESHOLD": "{{ params.model_drift_threshold }}",
        "DATA_DRIFT_PVALUE": "{{ params.data_drift_pvalue }}",
    }
    return DockerOperator(
        task_id="monitor_champion",
        image=image("trainer"),
        mounts=[airflow_mount(), *src_mount()],
        command=["sh", "-c", "python -m src.utils.sync_bucket preprocessed --mode pull && "
                             "python -m src.pipeline_steps.monitoring.monitor_champion"],
        do_xcom_push=True,  # dernière ligne de la sortie : retrain | alert | ok
        **args,
    )


@dag(dag_id="energy_monitoring", schedule=[PREPROCESSED], catchup=False, default_args=DEFAULT_ARGS,
     is_paused_upon_creation=True,  # activé en Partie 3 du TD, une fois les branches écrites
     max_active_runs=1, tags=TAGS + ["monitoring"], doc_md=__doc__,
     params={"model_drift_threshold": Param(0.2, type="number",
                                            description="Hausse relative de la MAE du champion tolérée"),
             "data_drift_pvalue": Param(0.001, type="number", description="Seuil de p-value du test K-S")})
def monitoring_dag():
    branch = BranchPythonOperator(task_id="branch_on_drift", python_callable=branch_on_monitoring)
    retrain = TriggerDagRunOperator(task_id=RETRAIN, trigger_dag_id="energy_train_model",
                                    conf={"trigger": "monitoring {{ run_id }}"})
    alert = BashOperator(task_id=ALERT, bash_command=(
        'echo "⚠️  drift des données sans dégradation du champion : pas de réentraînement. '
        'Voir le run MLflow de l\'expérience energy_monitoring."'))
    ok = EmptyOperator(task_id=NO_ACTION)
    end = BashOperator(task_id="end_pipeline", bash_command='echo "✅ Surveillance terminée"',
                       trigger_rule="none_failed_min_one_success")

    start_pipeline_task() >> monitor_task() >> branch >> [retrain, alert, ok] >> end


dag = monitoring_dag()
