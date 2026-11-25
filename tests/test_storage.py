import pytest

from app.services import storage
from tests.conftest import scored_df

SID = "a" * 32


def test_local_roundtrip_and_cache(app):
    df = scored_df([{"IncidentNumber": "INC1", "RESOLUCION": None}])
    storage.save_dataframe(SID, df)
    storage._cache.clear()
    loaded = storage.load_dataframe(SID)
    assert loaded["IncidentNumber"].tolist() == ["INC1"]
    assert storage.load_dataframe(SID) is loaded  # segunda lectura desde caché


def test_missing_session_returns_none(app):
    assert storage.load_dataframe("b" * 32) is None


def test_rejects_path_traversal(app):
    with pytest.raises(ValueError):
        storage.load_dataframe("../../etc")


class FakeBlob:
    store: dict = {}

    def __init__(self, name):
        self.name = name

    def upload_from_string(self, data, content_type=None):
        FakeBlob.store[self.name] = data

    def exists(self):
        return self.name in FakeBlob.store

    def download_as_bytes(self):
        return FakeBlob.store[self.name]


def test_gcs_backend(app, monkeypatch):
    app.config["GCS_BUCKET"] = "bucket-prueba"
    monkeypatch.setattr(storage, "_bucket", lambda name: type("B", (), {"blob": staticmethod(FakeBlob)})())
    df = scored_df([{"IncidentNumber": "INC1", "RESOLUCION": None}])
    storage.save_dataframe(SID, df)
    assert f"sessions/{SID}/resultado.parquet" in FakeBlob.store
    storage._cache.clear()
    assert storage.load_dataframe(SID)["IncidentNumber"].tolist() == ["INC1"]
