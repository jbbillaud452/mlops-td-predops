#!/bin/sh
# Versionne les données : dvc add -> git commit -> dvc push (-> git push si un remote existe).
#   dvc_commit.sh <dépôt> <message>
set -e
cd "$1"
git config user.email 'airflow@local'
git config user.name 'airflow'

# Liste de suivi : CRLF, commentaires et lignes vides ignorés
grep -vE '^[[:space:]]*(#|$)' .dvc/dvc_tracking_list.txt | tr -d '\r' | sed 's/\.dvc$//' | sort -u > /tmp/tracked
while read -r path; do
  if [ -e "$path" ]; then
    echo "[DVC] add $path"
    dvc add -q "$path"
    git add "$path.dvc"
  else
    echo "[DVC] $path absent, ignoré"
  fi
done < /tmp/tracked
git add .dvc/config .dvc/dvc_tracking_list.txt

if git diff --cached --quiet; then
  echo '[GIT] rien à commiter'
else
  git commit -q -m "$2"
  git log -1 --oneline
fi

dvc push
if git remote get-url origin >/dev/null 2>&1; then
  git push origin dvc
else
  echo '[GIT] aucun remote (mode local) : pas de push'
fi
