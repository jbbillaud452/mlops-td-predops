"""Synchronise data/<bucket>/ avec le bucket S3 du même nom.

    python -m src.utils.sync_bucket dataset --mode pull
"""
import argparse

from src.utils.common_utils import get_data_dir
from src.utils.s3_utils import pull_data, push_data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", help="nom du dossier local et du bucket")
    p.add_argument("--mode", choices=["push", "pull"], required=True)
    a = p.parse_args()
    sync = push_data if a.mode == "push" else pull_data
    n = sync(a.folder, get_data_dir() / a.folder)
    print(f"✅ {a.mode} {a.folder} : {n} fichier(s)")


if __name__ == "__main__":
    main()
