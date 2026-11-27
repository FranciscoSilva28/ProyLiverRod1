"""Scoring determinista (Python): Tiers de Dispositivo y Síntoma, AW vacío y score_total.

Flujo:
    df = score_tiers(clean(df))
    df = apply_ai_results(df, resultados)   # resultados de Gemini solo para aw_valido == True
    df = compute_totals(df)
"""

import pandas as pd

from app.core.constants import (
    CATEGORIZATION_SHORT_NAMES,
    CLOSURE_SHORT_NAMES,
    COL_CI,
    COL_INCIDENT,
    COLS_CATEGORIZATION,
    COLS_CLOSURE_PRODUCT,
    JUSTIFICACION_AW_VACIO,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA_AW,
    PTS_SINTOMA_POR_TIER,
    PTS_SOLUCION,
)
from app.core.schemas import EvaluacionTicket


class MissingEvaluations(ValueError):
    """Gemini no devolvió evaluación para algunos tickets con AW válido."""

    def __init__(self, incident_numbers: list[str]):
        self.incident_numbers = incident_numbers
        super().__init__(f"Faltan evaluaciones para {len(incident_numbers)} tickets")


def score_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """Puntos por Tiers válidos (Python, sin IA). Requiere df limpio.

    - Dispositivo: 5 pts por cada uno de AP, AQ, AR.
    - Síntoma: 5 pts por cada uno de AF, AG, AH.
    """
    df = df.copy()
    disp = df[COLS_CLOSURE_PRODUCT].notna()
    df["pts_dispositivo_tiers"] = disp.sum(axis=1) * PTS_DISPOSITIVO_POR_FUENTE
    df["_disp_texto"] = disp.apply(_describe, axis=1, args=(CLOSURE_SHORT_NAMES,))

    sint = df[COLS_CATEGORIZATION].notna()
    df["pts_sintoma_tiers"] = sint.sum(axis=1) * PTS_SINTOMA_POR_TIER
    df["_sint_texto"] = sint.apply(_describe, axis=1, args=(CATEGORIZATION_SHORT_NAMES,))
    return df


def _describe(valid_row: pd.Series, nombres: dict[str, str]) -> str:
    """Ej.: 'AF/AG/AH: 1 de 3 válidos (sin dato: AG, AH).'"""
    n = int(valid_row.sum())
    faltan = [nombres[c] for c in nombres if not valid_row[c]]
    texto = f"{'/'.join(nombres.values())}: {n} de {len(nombres)} válidos"
    return texto + (f" (sin dato: {', '.join(faltan)})." if faltan else ".")


def apply_ai_results(df: pd.DataFrame, resultados: list[EvaluacionTicket]) -> pd.DataFrame:
    """Combina las evaluaciones de Gemini con el df; AW inválido recibe 0 y justificación fija."""
    df = df.copy()
    by_id = {r.incident_number.strip(): r for r in resultados}

    pending = df.loc[df["aw_valido"], COL_INCIDENT]
    missing = [i for i in pending if i not in by_id]
    if missing:
        raise MissingEvaluations(missing)

    def pick(row: pd.Series) -> pd.Series:
        if not row["aw_valido"]:
            return pd.Series([False, False, False, JUSTIFICACION_AW_VACIO, JUSTIFICACION_AW_VACIO, JUSTIFICACION_AW_VACIO])
        r = by_id[row[COL_INCIDENT]]
        return pd.Series([
            r.dispositivo_en_aw, r.sintoma_cumple, r.solucion_cumple,
            r.justificacion_dispositivo, r.justificacion_sintoma, r.justificacion_solucion,
        ])

    cols = ["dispositivo_en_aw", "sintoma_cumple", "solucion_cumple",
            "_just_disp_aw", "_just_sint_aw", "justificacion_solucion"]
    df[cols] = df.apply(pick, axis=1) if len(df) else pd.DataFrame(columns=cols)
    return df


def compute_totals(df: pd.DataFrame) -> pd.DataFrame:
    """score_total = score_dispositivo + score_sintoma + score_solucion; arma columnas finales."""
    df = df.copy()
    disp_aw = df["dispositivo_en_aw"].astype(bool) * PTS_DISPOSITIVO_POR_FUENTE
    sint_aw = df["sintoma_cumple"].astype(bool) * PTS_SINTOMA_AW
    df["score_dispositivo"] = (df["pts_dispositivo_tiers"] + disp_aw).astype(int)
    df["score_sintoma"] = (df["pts_sintoma_tiers"] + sint_aw).astype(int)
    df["score_solucion"] = df["solucion_cumple"].astype(bool) * PTS_SOLUCION
    df["score_total"] = df["score_dispositivo"] + df["score_sintoma"] + df["score_solucion"]

    df["justificacion_dispositivo"] = df["_disp_texto"] + " AW: " + df["_just_disp_aw"].astype(str)
    df["justificacion_sintoma"] = df["_sint_texto"] + " AW: " + df["_just_sint_aw"].astype(str)
    df["Dispositivo"] = df[COL_CI].fillna("")

    return df.drop(columns=["_disp_texto", "_sint_texto", "_just_disp_aw", "_just_sint_aw"])
