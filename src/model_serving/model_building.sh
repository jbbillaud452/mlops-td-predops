#!/bin/sh
# Run MLflow -> store BentoML -> bento -> image Docker "energy-model-latest"
set -e
cd "$(dirname -- "$0")"

# 1) import du modèle dans le store BentoML
python build_step.py
. ./.env

# 2) construction du bento
sed -i "s|__MODEL_TAG__|$(cat bento_model_tag.txt)|g" bentofile.yaml
RAW_BENTO_TAG="$(bentoml build \
  --label "mlflow.run_id=${MLFLOW_RUN_ID}" \
  --label "mlflow.model_uri=${MODEL_URI}" \
  --output tag)"
BENTO_TAG="${RAW_BENTO_TAG#__tag__:}"
echo "BENTO_TAG=$BENTO_TAG"

# 3) image Docker, une par run MLflow
RUN_IMAGE="${IMAGE_REPO}:energy-model-run-${MLFLOW_RUN_ID}"
bentoml containerize "${BENTO_TAG}" \
  -t "${RUN_IMAGE}" \
  --label "io.mlflow.run_id=${MLFLOW_RUN_ID}" \
  --label "io.mlflow.model_uri=${MODEL_URI}"

# 4) c'est ce tag que docker compose déploie
docker image tag "${RUN_IMAGE}" "${IMAGE_REPO}:energy-model-latest"
