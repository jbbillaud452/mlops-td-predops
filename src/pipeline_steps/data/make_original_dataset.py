"""Crée le dataset initial : la série brute sans ses derniers jours, gardés pour l'enrichissement."""
from src.data_module import energy_data as data
from src.utils.common_utils import get_data_dir


def main():
    root = get_data_dir()
    df = data.original_dataset(data.read_csv(root / data.RAW_FILE))
    data.write_csv(df, root / data.DATASET_FILE)
    print(f"✅ dataset initial : {len(df)} lignes, du {df.index[0]} au {df.index[-1]}")


if __name__ == "__main__":
    main()
