"""Limpieza: normaliza texto en Tiers y marca valores inválidos."""

import pandas as pd

from app.core.constants import FORMULA_PREFIX, INVALID_VALUES


def is_valid(value) -> bool:
    """True si el valor no es vacío, None, SIN DATOS, IMOD, PENDIENTE ni fórmula sin evaluar."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return False
    text = str(value).strip()
    if text.startswith(FORMULA_PREFIX):
        return False
    return text.upper() not in INVALID_VALUES


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza columnas Tier y AW; agrega columnas booleanas de validez."""
    raise NotImplementedError
