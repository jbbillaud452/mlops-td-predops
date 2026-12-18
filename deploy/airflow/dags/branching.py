"""Fonctions de branche des DAGs : elles lisent la sortie d'une tâche Docker (XCom) et renvoient la tâche suivante.

Un DockerOperator avec do_xcom_push=True pousse dans XCom la fin de la sortie du conteneur. Les scripts
impriment leur verdict en dernière ligne ; le reste du bloc peut contenir d'autres lignes de log.

Pas d'import d'Airflow ici : ces fonctions se testent avec un faux `ti` (voir tests/test_branching.py).
"""

PROMOTE, KEEP = "promote_model.stop_model_serving", "promote_model.keep_current_model"
RETRAIN, ALERT, NO_ACTION = "trigger_training", "data_drift_alert", "no_action"


def last_line(xcom_value) -> str:
    """Dernière ligne non vide de la sortie poussée dans XCom ("" si la tâche n'a rien poussé)."""
    lines = [line.strip() for line in str(xcom_value or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def branch_on_model_promotion(**context) -> str:
    """Après model_comparison, qui imprime "true" (promouvoir) ou "false" (conserver)."""
    # TODO: Part 2 — give the branch its input.
    #   Pull the XCom of the task model_comparison (context["ti"].xcom_pull(task_ids=...)), keep its last
    #   line (last_line) and return PROMOTE if it is "true", KEEP otherwise.
    raise NotImplementedError("TODO: Part 2")


def branch_on_monitoring(**context) -> str:
    """Après monitor_champion, qui imprime "retrain", "alert" ou "ok"."""
    # TODO: Part 3 — same mechanism, with three outcomes.
    #   Pull the XCom of monitor_champion and return RETRAIN, ALERT or NO_ACTION.
    #   Anything else is a bug of the monitoring step: raise a ValueError rather than pick a branch.
    raise NotImplementedError("TODO: Part 3")
