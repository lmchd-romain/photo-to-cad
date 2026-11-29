import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demo"))


@pytest.fixture(scope="session")
def synthetic(tmp_path_factory):
    """Séance synthétique de 7 vues (environ 30 s de rendu), partagée par les tests."""
    import synth

    out = tmp_path_factory.mktemp("synthetic")
    synth.main(str(out))
    return out
