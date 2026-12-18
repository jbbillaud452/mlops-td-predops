import json

from src import tracer
from src.data_module import energy_data as data


def test_tracer_records_calls_in_order(tmp_path, monkeypatch):
    monkeypatch.setattr(tracer, "TRACE_DIR", tmp_path)
    with tracer.trace("t"):
        data.train_test(data.synthetic(days=800))
    calls = tracer.call_tree([json.loads(line) for line in tracer.run_file().read_text().splitlines()])
    assert [c["fn"] for c in calls] == ["energy_data.synthetic", "energy_data.train_test"]
    assert calls[0]["result"]["shape"] == [800, 2]
