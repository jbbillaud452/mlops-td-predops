import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_app(service_dir: str, module: str):
    """Charge l'app d'un service de docker/ (plusieurs services ont un fichier service.py)."""
    path = ROOT / "docker" / service_dir / f"{module}.py"
    name = f"{service_dir.replace('-', '_')}_{module}"
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(path.parent))


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKDIR", str(tmp_path))
    return tmp_path
