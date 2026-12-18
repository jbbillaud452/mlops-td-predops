#!/usr/bin/env bash
# Construit les images du projet.
#   docker/docker-images-build.sh                  # toutes, en local
#   docker/docker-images-build.sh trainer bentoml  # seulement celles-ci
#   PUSH=1 docker/docker-images-build.sh           # et les pousse sur le registre
#   IMAGE_SOURCE=https://github.com/<owner>/<repo>  # label qui rattache l'image au dépôt (ghcr.io)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

ENV_FILE=deploy/compose/.env
[[ -f "$ENV_FILE" ]] || ENV_FILE=deploy/compose/.env.example
env_value() { sed -n "s/^$1=//p" "$ENV_FILE"; }
REPO="${IMAGE_REPO:-$(env_value IMAGE_REPO)}"
TAG="${IMAGE_TAG:-$(env_value IMAGE_TAG)}"

ALL=(airflow api-gateway auth-service bentoml dataprep drift-detector dvc mlflow reverse-proxy streamlit trainer)
[[ $# -gt 0 ]] && ALL=("$@")

for role in "${ALL[@]}"; do
  dir="docker/${role}"
  [[ "$role" == auth-service ]] && dir=docker/auth_service
  image="${REPO}:${role}-${TAG}"
  echo "=== ${image}"
  docker build -f "${dir}/Dockerfile" -t "$image" \
    ${IMAGE_SOURCE:+--label "org.opencontainers.image.source=${IMAGE_SOURCE}"} .
  if [[ "${PUSH:-0}" == 1 ]]; then docker push "$image"; fi
done
