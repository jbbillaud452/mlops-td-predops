"""P4 — champion / challenger: promote the better model and ship it to BentoML.

    python -m src.promote             # challenger = latest registered version
    python -m src.promote --force     # promote even if it does not beat the champion

1. score champion and challenger on the same last N_TEST days of current data;
2. if the challenger wins: move the MLflow alias @champion to it;
3. save the champion into the BentoML model store and ask the running service to reload.
"""
import argparse
import json
import os
import urllib.request

import bentoml
from mlflow import MlflowClient

from src import data, train
from src.tracer import trace

BENTO_URL = os.getenv("BENTO_URL", "http://localhost:3000")


def challenger_version() -> str:
    versions = MlflowClient().search_model_versions(f"name='{train.MODEL_NAME}'")
    return str(max(int(v.version) for v in versions))


def score(model) -> float:
    y_train, y_test = data.train_test(data.current())
    return train.metrics(y_test, train.forecast(model, y_train, len(y_test)))["mae"]


def to_bentoml(version: str) -> str:
    """Copy the champion from the MLflow registry into BentoML's model store."""
    model = train.load()
    with bentoml.models.create(
            train.MODEL_NAME, labels={"stage": "production", "mlflow_version": version},
            metadata={"order": list(model.model.order), "seasonal": list(model.model.seasonal_order)}) as ref:
        model.save(ref.path_of("model.pkl"))
    return str(ref.tag)


def reload_service() -> str:
    req = urllib.request.Request(f"{BENTO_URL}/reload", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=30).read().decode()
    except OSError as e:  # the service is optional: the model store is the source of truth
        return f"service not reachable ({e}); it will pick the model up at next start"


def promote(force: bool = False) -> dict:
    client = MlflowClient()
    champ_v = str(client.get_model_version_by_alias(train.MODEL_NAME, "champion").version)
    chall_v = challenger_version()
    champ_mae = score(train.load())
    chall_mae = score(train.load(chall_v))
    promoted = chall_v != champ_v and (force or chall_mae < champ_mae)
    if promoted:
        client.set_registered_model_alias(train.MODEL_NAME, "champion", chall_v)
        client.set_model_version_tag(train.MODEL_NAME, champ_v, "retired_by", chall_v)
    result = {"champion": champ_v, "champion_mae": champ_mae, "challenger": chall_v,
              "challenger_mae": chall_mae, "promoted": promoted}
    if promoted or not bentoml.models.list(train.MODEL_NAME):  # first run: ship the bootstrap champion
        result["bento_tag"] = to_bentoml(chall_v if promoted else champ_v)
        result["service"] = reload_service()
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--force", action="store_true")
    with trace("promote"):
        promote(p.parse_args().force)
