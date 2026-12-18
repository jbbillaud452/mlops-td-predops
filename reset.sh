#!/usr/bin/env bash
# Remet la stack à zéro : efface tout ce que les DAGs ont produit (runs et modèles MLflow, buckets S3,
# historique Airflow, dépôt DVC, modèles servis) et garde le code, ainsi que REPORT.md et evidence/.
# Ensuite, ./start.sh repart d'un état neuf (bootstrap compris).
#
#   ./reset.sh          demande confirmation
#   ./reset.sh --yes    sans confirmation
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
COMPOSE_DIR="deploy/compose"
ENV_FILE="$COMPOSE_DIR/.env"

die() { echo "❌ $*" >&2; exit 1; }
# timeout n'existe pas sur macOS : sans lui, on attend Docker sans limite
if command -v timeout >/dev/null; then docker_ok() { timeout 20 docker info >/dev/null 2>&1; }; else docker_ok() { docker info >/dev/null 2>&1; }; fi
docker_ok || die "Docker ne répond pas (Docker Desktop figé ? le redémarrer)"
[[ -f "$ENV_FILE" ]] || die "$ENV_FILE introuvable : la stack n'a jamais été lancée, rien à effacer"
set -a; source "$ENV_FILE"; set +a

cat <<MSG
Seront effacés :
  - les conteneurs de la stack (projet docker compose « predops »)
  - les volumes predops_* : runs et modèles MLflow, buckets S3, base Airflow, dépôt DVC
  - les images des modèles servis (${IMAGE_REPO}:energy-model-*)
  - deploy/airflow/logs/ et mlruns/
Seront gardés : le code, REPORT.md, evidence/ et les images de la stack.
MSG
if [[ "${1:-}" != --yes ]]; then
  read -r -p "Continuer ? [o/N] " answer
  [[ "$answer" =~ ^[oOyY]$ ]] || { echo "Annulé."; exit 0; }
fi

echo "=== Conteneurs ==="
(cd "$COMPOSE_DIR" && docker compose --profile serving down --remove-orphans --volumes)
docker compose --env-file "$ENV_FILE" -f bootstrap/docker-compose.yml down --remove-orphans >/dev/null 2>&1 || true
# conteneurs lancés par les DockerOperators et encore branchés sur le réseau de la stack
leftovers=$(docker ps -aq --filter network=predops-network)
[[ -z "$leftovers" ]] || docker rm -f $leftovers >/dev/null
docker network rm predops-network >/dev/null 2>&1 || true

echo "=== Volumes ==="
for v in $(docker volume ls -q --filter name='^predops_'); do
  docker volume rm "$v" >/dev/null && echo "supprimé : $v"
done

echo "=== Images des modèles ==="
images=$(docker images --format '{{.Repository}}:{{.Tag}}' | grep -F "${IMAGE_REPO}:energy-model-" || true)
[[ -z "$images" ]] || docker rmi $images >/dev/null
echo "${images:-aucune}" | sed 's/^/supprimée : /'

echo "=== Fichiers locaux ==="
# les logs Airflow peuvent appartenir à un autre utilisateur : on les efface depuis un conteneur
for d in deploy/airflow/logs mlruns; do
  [[ -d "$d" ]] && docker run --rm -v "$PWD/$d:/d" alpine sh -c 'rm -rf /d/* /d/.[!.]*' && echo "vidé : $d"
done
rmdir mlruns 2>/dev/null || true

echo
echo "✅ Stack remise à zéro. Relancer : ./start.sh"
