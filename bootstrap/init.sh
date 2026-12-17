#!/usr/bin/env bash
# Prépare les volumes : dépôt Git + DVC avec les données brutes téléchargées, buckets S3. Appelé par start.sh.
# Les bases (Airflow, MLflow) partent vides : la stack les initialise au premier démarrage.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

ENV_FILE=../deploy/compose/.env
set -a; source "$ENV_FILE"; set +a

REPO_DIR="${WORKDIR}/dvc_data/mlops-td-predops"
dc() { docker compose --env-file "$ENV_FILE" -f docker-compose.yml "$@"; }
trap 'dc down --remove-orphans >/dev/null 2>&1 || true' EXIT

echo "=== Phase 0 : volumes ==="
dc run --rm --user 0:0 dvc sh -c "chown ${AIRFLOW_UID}:0 ${WORKDIR}/* && chmod 775 ${WORKDIR}/*"

echo "=== Phase 1 : dépôt Git + DVC, données brutes ==="
# Dépôt Git + DVC dans le volume, avec un remote DVC sur disque : aucun compte requis
dc run --rm dvc /src/dvc_init_local.sh /host_repo "$REPO_DIR" "${WORKDIR}/dvc_data/dvc-remote"
# data/energy.csv s'il existe, sinon le pic journalier RTE téléchargé (série synthétique hors ligne)
dc run --rm dataprep python -m src.pipeline_steps.data.make_raw_dataset \
  --source /host_repo/data/energy.csv --out "$REPO_DIR/data/raw/energy.csv"
dc run --rm dvc /src/dvc_commit.sh "$REPO_DIR" "bootstrap : données brutes"

echo "=== Phase 2 : buckets S3 ==="
dc up -d --wait s3-storage
dc run --rm dataprep python -m src.utils.s3_mirror init --root "$REPO_DIR/data"

dc run --rm dvc touch "${WORKDIR}/dvc_data/.bootstrap_done"
echo "=== Bootstrap terminé ==="
