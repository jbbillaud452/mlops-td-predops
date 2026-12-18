import pandas as pd
import pytest

from src.data_module import energy_data as data
from src.pipeline_steps.data import enrich_dataset, make_original_dataset, preprocessing


def test_synthetic_data_passes_contract():
    assert data.validate(data.synthetic())["rows"] == 6 * 365


@pytest.mark.parametrize("kind", ["level", "trend", "noise", "heatwave"])
def test_drift_changes_the_batch(kind):
    batch = data.synthetic().iloc[-60:]
    assert not data.drift(batch, kind, 0.2).equals(batch.round(1))


def test_rte_peak_reads_the_odre_export(tmp_path):
    csv = tmp_path / "pic.csv"
    csv.write_text("\ufeffdate,pic_journalier_consommation,temperature_moyenne,temperature_reference\n"
                   "2026-01-02,80000.0,2.0,5.0\n2021-01-01,70000.0,3.0,5.0\n2026-01-01,81234.0,1.5,5.0\n")
    df = data.rte_peak(str(csv), years=4)
    assert list(df.columns) == [data.TARGET, "temperature"] and df.index.name == data.DATE_COL
    assert list(df.index) == [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-02")]   # trié, 2021 écarté
    assert df[data.TARGET].iloc[0] == 81.234                                              # MW -> GW


def test_heatwave_uses_the_temperature_sensitivity():
    batch = data.synthetic().iloc[-60:]
    hot = data.drift(batch, "heatwave", 0.2, sensitivity=-2.0)
    assert (hot["temperature"] - batch["temperature"]).round(1).eq(10).all()
    assert ((hot[data.TARGET] - batch[data.TARGET]).round(3) == -20).all()


def test_next_batch_follows_dataset_without_overlap():
    hours = pd.date_range("2024-01-01", periods=24 * 10, freq="h", name=data.DATE_COL)
    raw = pd.DataFrame({data.TARGET: 1.0}, index=hours)
    dataset = data.original_dataset(raw, share=0.5)       # 9 jours d'écart : jusqu'au 5 inclus
    assert dataset.index[-1] == pd.Timestamp("2024-01-05 23:00")
    batch = data.next_batch(raw, dataset, n_days=2)
    assert (batch.index[0], batch.index[-1]) == (pd.Timestamp("2024-01-06"), pd.Timestamp("2024-01-07 23:00"))


def test_create_enrich_preprocess(workdir, monkeypatch):
    raw = data.synthetic()
    data.write_csv(raw, workdir / "data" / data.RAW_FILE)
    make_original_dataset.main()
    monkeypatch.setenv("DRIFT_KIND", "level")
    enrich_dataset.main()
    preprocessing.main()
    out = data.read_csv(workdir / "data" / data.PREPROCESSED_FILE)
    assert len(out) == len(data.original_dataset(raw)) + data.N_NEW
    assert len(data.original_dataset(raw)) == pytest.approx(len(raw) * data.INITIAL_SHARE, abs=1)
    assert out[data.TARGET].iloc[-1] > raw.loc[out.index[-1], data.TARGET] * 1.1


def test_enrich_stops_when_raw_is_exhausted(workdir):
    raw = data.synthetic()
    data.write_csv(raw, workdir / "data" / data.RAW_FILE)
    data.write_csv(raw, workdir / "data" / data.DATASET_FILE)
    with pytest.raises(SystemExit):
        enrich_dataset.main()
