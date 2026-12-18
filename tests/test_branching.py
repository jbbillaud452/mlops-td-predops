"""Fonctions de branche des DAGs, testées avec un faux `ti` (pas besoin d'Airflow)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy" / "airflow" / "dags"))
import branching  # noqa: E402


class FakeTI:
    def __init__(self, **xcoms):
        self.xcoms = xcoms

    def xcom_pull(self, task_ids):
        return self.xcoms.get(task_ids)


@pytest.mark.parametrize("output, expected", [
    ("true", branching.PROMOTE),
    ("champion (abc) : {...}\ncandidat : {...}\ntrue\n", branching.PROMOTE),  # plusieurs lignes de log
    ("false", branching.KEEP),
    (None, branching.KEEP),                                                  # rien poussé dans XCom
])
def test_branch_on_model_promotion(output, expected):
    assert branching.branch_on_model_promotion(ti=FakeTI(model_comparison=output)) == expected


@pytest.mark.parametrize("output, expected", [
    ("📊 champion v3 : ...\nretrain", branching.RETRAIN),
    ("alert", branching.ALERT),
    ("ok\n", branching.NO_ACTION),
])
def test_branch_on_monitoring(output, expected):
    assert branching.branch_on_monitoring(ti=FakeTI(monitor_champion=output)) == expected


@pytest.mark.parametrize("output", [None, "", "Traceback ...\nKeyError: 'mae'"])
def test_branch_on_monitoring_refuses_unexpected_output(output):
    with pytest.raises(ValueError):
        branching.branch_on_monitoring(ti=FakeTI(monitor_champion=output))
