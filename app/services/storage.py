"""Estado de sesión: archivo subido y .parquet procesado, por session_id.

- Con GCS_BUCKET: el .parquet vive en gs://<bucket>/sessions/<session_id>/resultado.parquet
  (cualquier instancia de Cloud Run puede leerlo).
- Sin GCS_BUCKET: disco local en LOCAL_SESSIONS_DIR (desarrollo).

El archivo subido siempre se guarda en disco local: lo procesa la misma instancia que lo recibió.
Recomendado en el bucket: regla de ciclo de vida que borre `sessions/` tras N días (datos internos).
"""

import io
import threading
import uuid
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

import pandas as pd
from flask import current_app

PARQUET = "resultado.parquet"
_CACHE_MAX = 4
_cache: "OrderedDict[str, pd.DataFrame]" = OrderedDict()
_cache_lock = threading.Lock()


def new_session_id() -> str:
    return uuid.uuid4().hex


def _valid_sid(session_id: str) -> str:
    # session_id viene de la cookie firmada, pero se valida para evitar rutas arbitrarias
    return uuid.UUID(hex=session_id).hex


def _local_dir(session_id: str) -> Path:
    path = Path(current_app.config["LOCAL_SESSIONS_DIR"]) / _valid_sid(session_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


@lru_cache(maxsize=1)
def _bucket(name: str):
    from google.cloud import storage as gcs  # import diferido: no se requiere en local

    return gcs.Client().bucket(name)


def _blob(session_id: str):
    return _bucket(current_app.config["GCS_BUCKET"]).blob(f"sessions/{_valid_sid(session_id)}/{PARQUET}")


def save_upload(session_id: str, file_storage, extension: str) -> Path:
    path = _local_dir(session_id) / f"input{extension}"
    file_storage.save(path)
    return path


def save_dataframe(session_id: str, df: pd.DataFrame) -> None:
    if current_app.config["GCS_BUCKET"]:
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        _blob(session_id).upload_from_string(buf.getvalue(), content_type="application/vnd.apache.parquet")
    else:
        df.to_parquet(_local_dir(session_id) / PARQUET, index=False)
    _cache_put(session_id, df)


def load_dataframe(session_id: str) -> pd.DataFrame | None:
    sid = _valid_sid(session_id)
    with _cache_lock:
        if sid in _cache:
            _cache.move_to_end(sid)
            return _cache[sid]

    if current_app.config["GCS_BUCKET"]:
        blob = _blob(sid)
        if not blob.exists():
            return None
        df = pd.read_parquet(io.BytesIO(blob.download_as_bytes()))
    else:
        path = _local_dir(sid) / PARQUET
        if not path.exists():
            return None
        df = pd.read_parquet(path)
    if "evaluable" not in df.columns:
        return None  # análisis de una versión anterior (sin regla de Status): hay que re-analizar
    _cache_put(sid, df)
    return df


def _cache_put(session_id: str, df: pd.DataFrame) -> None:
    sid = _valid_sid(session_id)
    with _cache_lock:
        _cache[sid] = df
        _cache.move_to_end(sid)
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
