"""Estado de sesión: archivo subido y .parquet procesado, por session_id.

Por ahora guarda en disco local (LOCAL_SESSIONS_DIR). En Cloud Run se reemplaza por
Cloud Storage (GCS_BUCKET) manteniendo las mismas funciones.
"""

import uuid
from pathlib import Path

import pandas as pd
from flask import current_app


def new_session_id() -> str:
    return uuid.uuid4().hex


def _session_dir(session_id: str) -> Path:
    # session_id viene de la cookie firmada, pero se valida para evitar rutas arbitrarias
    sid = uuid.UUID(hex=session_id).hex
    path = Path(current_app.config["LOCAL_SESSIONS_DIR"]) / sid
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_upload(session_id: str, file_storage, extension: str) -> Path:
    path = _session_dir(session_id) / f"input{extension}"
    file_storage.save(path)
    return path


def save_dataframe(session_id: str, df: pd.DataFrame) -> None:
    df.to_parquet(_session_dir(session_id) / "resultado.parquet", index=False)


def load_dataframe(session_id: str) -> pd.DataFrame | None:
    path = _session_dir(session_id) / "resultado.parquet"
    return pd.read_parquet(path) if path.exists() else None
