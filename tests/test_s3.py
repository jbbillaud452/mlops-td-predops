import pytest
from moto.server import ThreadedMotoServer

from src.utils import s3_mirror, s3_utils


@pytest.fixture
def s3(monkeypatch):
    server = ThreadedMotoServer(port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    monkeypatch.setenv("S3_ENDPOINT_URL", f"http://{host}:{port}")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    yield
    server.stop()


def test_init_then_backup_roundtrip(s3, tmp_path):
    src = tmp_path / "src"
    (src / "raw").mkdir(parents=True)
    (src / "raw" / "energy.csv").write_text("a")
    (src / "mlflow-artifacts" / "1" / "x").mkdir(parents=True)
    (src / "mlflow-artifacts" / "1" / "x" / "model.pkl").write_bytes(b"b")
    s3_mirror.init(src)
    s3_mirror.init(src)  # relançable
    s3_mirror.backup(tmp_path / "out")
    assert (tmp_path / "out" / "mlflow-artifacts" / "1" / "x" / "model.pkl").read_bytes() == b"b"


def test_missing_bucket(s3, tmp_path):
    with pytest.raises(s3_utils.BucketNotFoundError):
        s3_utils.pull_data("absent", tmp_path)
