"""Ajoute au dataset les jours suivants de la série brute, avec une dérive simulée facultative.

Variables d'environnement : N_NEW_DAYS, DRIFT_KIND (none|level|trend|noise|heatwave), DRIFT_MAGNITUDE.
"""
import os

import pandas as pd

from src.data_module import energy_data as data
from src.utils.common_utils import get_data_dir


def main():
    root = get_data_dir()
    n_days = int(os.getenv("N_NEW_DAYS", data.N_NEW))
    kind = os.getenv("DRIFT_KIND", "none")
    magnitude = float(os.getenv("DRIFT_MAGNITUDE", "0.2"))

    dataset = data.read_csv(root / data.DATASET_FILE)
    batch = data.next_batch(data.read_csv(root / data.RAW_FILE), dataset, n_days)
    if batch.empty:
        raise SystemExit("❌ plus de nouvelles données dans raw : relancer energy_create_dataset "
                         "pour repartir du dataset initial")
    # Sensibilité à la température estimée sur tout l'historique, plus fiable que sur le seul lot
    sensitivity = data.temperature_sensitivity(dataset) if "temperature" in dataset else None
    enriched = pd.concat([dataset, data.drift(batch, kind, magnitude, sensitivity=sensitivity)])
    data.write_csv(enriched, root / data.DATASET_FILE)
    print(f"✅ {len(batch)} lignes ajoutées (dérive : {kind}), dataset jusqu'au {enriched.index[-1]}")


if __name__ == "__main__":
    main()
