import os
from pathlib import Path


def get_workdir() -> Path:
    """Racine de travail : $WORKDIR dans les conteneurs, racine du repo en local."""
    return Path(os.getenv("WORKDIR") or Path(__file__).resolve().parents[2])


def get_data_dir() -> Path:
    return get_workdir() / "data"
