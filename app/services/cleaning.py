"""Limpieza: normaliza texto en Tiers y marca valores inválidos."""

import pandas as pd

from app.core.constants import (
    COL_INCIDENT,
    COL_LAST_RESOLVED,
    COL_RESOLUCION,
    COL_STATUS,
    COLS_TIER,
    FORMULA_PREFIX,
    INVALID_VALUES,
    LAST_RESOLVED_FORMAT,
    STATUS_EVALUABLES,
)


def is_valid(value) -> bool:
    """True si el valor no es vacío, None, SIN DATOS, IMOD, PENDIENTE ni fórmula sin evaluar."""
    if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NA:
        return False
    text = " ".join(str(value).split())  # colapsa espacios dobles/tabs: 'SIN  DATOS' → 'SIN DATOS'
    if text.startswith(FORMULA_PREFIX):
        return False
    return text.upper() not in INVALID_VALUES


def is_valid_aw(value) -> bool:
    """AW válido: pasa is_valid y tiene al menos una letra o dígito (descarta '.', '-', etc.).

    Una línea separadora de plantilla ('===\\nHola ! Te comparto…', 223 tickets cerrados en el archivo
    real) no es una fórmula: se ignoran los '=' iniciales si son dos o más y se evalúa el resto.
    Un solo '=' ('=CONCATENATE(…)') sigue siendo fórmula sin evaluar → inválido.
    """
    if isinstance(value, str) and value.lstrip().startswith(FORMULA_PREFIX * 2):
        value = value.lstrip().lstrip(FORMULA_PREFIX)
    return is_valid(value) and any(ch.isalnum() for ch in str(value))


def _normalize_tier(value):
    """Mayúsculas y espacios colapsados ('Hardware ' → 'HARDWARE'); inválido → NA."""
    if not is_valid(value):
        return pd.NA
    return " ".join(str(value).split()).upper()


def _parse_dates(series: pd.Series) -> pd.Series:
    """Formato del export ('05/07/2026, 12:05:22 PM'); si la celda era fecha real, formato ISO."""
    parsed = pd.to_datetime(series, format=LAST_RESOLVED_FORMAT, errors="coerce")
    pending = parsed.isna() & series.notna()
    if pending.any():
        parsed[pending] = pd.to_datetime(series[pending], format="ISO8601", errors="coerce")
    return parsed


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza Tiers, limpia AW y fechas, y agrega las columnas booleanas `aw_valido` y
    `evaluable` (Status Cerrado/Resuelto: el único caso que recibe score)."""
    df = df.copy()

    df[COL_INCIDENT] = df[COL_INCIDENT].str.strip()

    for col in COLS_TIER:
        df[col] = df[col].map(_normalize_tier).astype("string")

    df[COL_RESOLUCION] = df[COL_RESOLUCION].str.strip()
    df["aw_valido"] = df[COL_RESOLUCION].map(is_valid_aw).astype(bool)

    status = df[COL_STATUS].map(lambda v: " ".join(str(v).split()).upper() if is_valid(v) else "")
    df["evaluable"] = status.isin(STATUS_EVALUABLES).astype(bool)

    df[COL_LAST_RESOLVED] = _parse_dates(df[COL_LAST_RESOLVED])

    return df
