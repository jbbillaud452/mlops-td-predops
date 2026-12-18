#!/usr/bin/env bash
# Télécharge les images, initialise les volumes au premier lancement, démarre la stack.
#   ./start.sh            démarrage normal : images du registre (IMAGE_REPO)
#   ./start.sh --build    construit toutes les images depuis les sources (mainteneurs)
# Sans deploy/compose/docker-compose.yml (branche main du TD, bootstrap seul), seules les images du
# bootstrap sont tirées et la stack n'est pas démarrée.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
ROOT_DIR="$(pwd -P)"
COMPOSE_DIR="$ROOT_DIR/deploy/compose"
ENV_FILE="$COMPOSE_DIR/.env"
DEPLOY=true; [[ -f "$COMPOSE_DIR/docker-compose.yml" ]] || DEPLOY=false

die() { echo "❌ $*" >&2; exit 1; }
set_env() { sed -i.bak "s|^$1=.*|$1=$2|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"; }

# timeout n'existe pas sur macOS : sans lui, on attend Docker sans limite
if command -v timeout >/dev/null; then docker_ok() { timeout 20 docker info >/dev/null 2>&1; }; else docker_ok() { docker info >/dev/null 2>&1; }; fi
docker_ok || die "Docker ne répond pas (Docker Desktop : activer l'intégration WSL)"
docker compose version >/dev/null 2>&1 || die "plugin docker compose introuvable"

echo "=== Phase A : configuration ==="
if [[ ! -f "$ENV_FILE" ]]; then
  cp "$ENV_FILE.example" "$ENV_FILE"
  set_env AIRFLOW_JWT_SECRET "$(od -An -tx1 -N32 /dev/urandom | tr -d ' \n')"
fi
set_env PROJECT_DIR "$ROOT_DIR"
set_env AIRFLOW_UID "$(id -u)"
# Groupe du socket vu depuis un conteneur : diffère de l'hôte avec Docker Desktop
set_env DOCKER_GID "$(docker run --rm -v /var/run/docker.sock:/var/run/docker.sock alpine stat -c %g /var/run/docker.sock)"
set -a; source "$ENV_FILE"; set +a
$DEPLOY && mkdir -p deploy/airflow/{config,plugins,logs}

echo "=== Phase B : images ==="
if [[ "${1:-}" == --build ]]; then
  docker/docker-images-build.sh   # mainteneurs : images construites depuis les sources
else
  # Images publiées par la CI sur le registre du dépôt. Toutes, y compris celles que seul Airflow lance
  # (trainer, bentoml) : sinon une image « latest » déjà présente ne serait jamais mise à jour.
  roles=(dataprep dvc)   # bootstrap
  $DEPLOY && roles+=(airflow api-gateway auth-service bentoml drift-detector mlflow reverse-proxy streamlit trainer)
  for role in "${roles[@]}"; do
    image="${IMAGE_REPO}:${role}-${IMAGE_TAG}"
    docker pull -q "$image" >/dev/null 2>&1 \
      || docker image inspect "$image" >/dev/null 2>&1 \
      || die "image $image introuvable sur le registre et en local (./start.sh --build pour la construire)"
  done
  echo "à jour depuis ${IMAGE_REPO}"
fi

echo "=== Phase C : bootstrap ==="
if docker volume inspect predops_dvc_data >/dev/null 2>&1 \
  && docker run --rm -v predops_dvc_data:/dvc_data alpine test -f /dvc_data/.bootstrap_done; then
  echo "déjà fait, ignoré"
else
  bash bootstrap/init.sh
fi

if ! $DEPLOY; then
  echo "✅ Bootstrap terminé : volumes predops_* prêts (docker volume ls | grep predops)"
  exit 0
fi

echo "=== Phase D : déploiement ==="
cd "$COMPOSE_DIR"
profile=()
if docker image inspect "${IMAGE_REPO}:energy-model-latest" >/dev/null 2>&1; then
  profile=(--profile serving)
else
  echo "ℹ️  aucun modèle construit : model-serving démarrera à la fin du DAG energy_train_model"
fi
docker compose "${profile[@]}" up -d

cat <<MSG

✅ Stack démarrée
   Streamlit  http://localhost:8501     Airflow     http://localhost:8080 (${_AIRFLOW_WWW_USER_USERNAME} / ${_AIRFLOW_WWW_USER_PASSWORD})
   MLflow     http://localhost:5000     Grafana     http://localhost:3000
   S3         http://localhost:9001/rustfs/console/
   Drift      http://localhost:8003
MSG
if [[ ${#profile[@]} -eq 0 ]]; then
  echo "   Premier modèle : lancer energy_create_dataset puis energy_train_model dans Airflow."
fi
