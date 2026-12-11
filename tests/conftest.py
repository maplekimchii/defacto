import pytest


@pytest.fixture(autouse=True)
def _own_data_dir(monkeypatch, tmp_path):
    """No test reads or writes the reader's real history and feed cache (~/.defacto)."""
    monkeypatch.setenv("DEFACTO_DATA", str(tmp_path))
