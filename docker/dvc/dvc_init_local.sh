#!/bin/sh
# Bootstrap local : clone le dépôt de l'hôte et y initialise DVC avec un remote sur disque.
#   dvc_init_local.sh <dépôt hôte monté> <dépôt cible> <remote DVC>
set -e
HOST_REPO="$1"; REPO="$2"; DVC_REMOTE="$3"

if [ ! -d "$REPO/.git" ]; then
  git clone "$HOST_REPO" "$REPO"
  # L'hôte est monté en lecture seule, il ne sert qu'à initialiser : aucun push vers lui
  git -C "$REPO" remote remove origin
fi
cd "$REPO"
git checkout -B dvc
[ -f .dvc/.gitignore ] || dvc init -q -f
cp "$HOST_REPO/.dvc/dvc_tracking_list.txt" .dvc/dvc_tracking_list.txt
mkdir -p "$DVC_REMOTE" data/raw
dvc remote add -q -f -d origin "$DVC_REMOTE"
