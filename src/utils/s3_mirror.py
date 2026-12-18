"""Miroir entre tous les buckets et le dossier data/ du dépôt versionné par DVC.

    python -m src.utils.s3_mirror init   --root <repo>/data   # crée les buckets, les remplit
    python -m src.utils.s3_mirror backup --root <repo>/data   # sauvegarde les buckets
"""
import argparse
import os
from pathlib import Path

from src.utils.s3_utils import BUCKETS, ensure_bucket, pull_data, push_data, s3_client


def all_buckets() -> list[str]:
    return BUCKETS + [os.getenv("S3_MLFLOW_BUCKET", "mlflow-artifacts")]


def init(root: Path) -> None:
    client = s3_client()
    for bucket in all_buckets():
        ensure_bucket(client, bucket)
        if (root / bucket).is_dir():
            push_data(bucket, root / bucket, client)


def backup(root: Path) -> None:
    client = s3_client()
    for bucket in all_buckets():
        if bucket == "raw":  # source immuable, déjà versionnée au bootstrap
            continue
        print(f"✅ {bucket} : {pull_data(bucket, root / bucket, client)} fichier(s)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["init", "backup"])
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    {"init": init, "backup": backup}[a.mode](a.root)
