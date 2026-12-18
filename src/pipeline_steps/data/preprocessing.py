"""Passe le dataset au pas journalier, comble les trous et vérifie le contrat de données."""
from src.data_module import energy_data as data
from src.utils.common_utils import get_data_dir


def main():
    root = get_data_dir()
    df = data.to_daily(data.read_csv(root / data.DATASET_FILE))
    print(f"🔎 contrôles OK : {data.validate(df)}")
    data.write_csv(df, root / data.PREPROCESSED_FILE)


if __name__ == "__main__":
    main()
