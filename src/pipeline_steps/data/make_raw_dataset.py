"""Bootstrap : place la série brute dans data/raw/.

Par ordre de préférence : le CSV fourni (--source), le pic journalier RTE téléchargé depuis ODRÉ,
une série synthétique si le téléchargement échoue (poste hors ligne).
"""
import argparse
from pathlib import Path

from src.data_module import energy_data as data

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True, help="CSV réel, facultatif")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.source.exists():
        print(f"📂 données fournies : {a.source}")
        df = data.read_csv(a.source)
    else:
        try:
            df = data.rte_peak()
            print("🌐 pic journalier RTE (ODRÉ), depuis 2012")
        except Exception as e:  # noqa: BLE001 - tout échec réseau ramène à la série synthétique
            print(f"🧪 téléchargement impossible ({e}) : génération d'une série synthétique")
            df = data.synthetic()
    data.write_csv(df, a.out)
    print(f"✅ {len(df)} lignes écrites dans {a.out}, du {df.index[0].date()} au {df.index[-1].date()}")
