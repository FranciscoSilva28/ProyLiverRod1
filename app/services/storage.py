"""Estado de sesión en Cloud Storage: archivo subido, .parquet procesado y progreso."""

import pandas as pd


def save_dataframe(session_id: str, df: pd.DataFrame) -> None:
    raise NotImplementedError


def load_dataframe(session_id: str) -> pd.DataFrame:
    raise NotImplementedError
