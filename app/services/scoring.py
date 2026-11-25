"""Scoring determinista (Python): Dispositivo AP/AQ/AR, AW vacío y score_total.

Flujo:
    df = score_dispositivo_tiers(clean(df))
    df = apply_ai_results(df, resultados)   # resultados de Gemini solo para aw_valido == True
    df = compute_totals(df)
"""

import pandas as pd

from app.core.constants import (
    CLOSURE_SHORT_NAMES,
    COL_CI,
    COL_INCIDENT,
    COLS_CLOSURE_PRODUCT,
    JUSTIFICACION_AW_VACIO,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA,
    PTS_SOLUCION,
)
from app.core.schemas import EvaluacionTicket


class MissingEvaluations(ValueError):
    """Gemini no devolvió evaluación para algunos tickets con AW válido."""

    def __init__(self, incident_numbers: list[str]):
        self.incident_numbers = incident_numbers
        super().__init__(f"Faltan evaluaciones para {len(incident_numbers)} tickets")


def score_dispositivo_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """5 pts por cada fuente válida en AP, AQ, AR (fuentes 1-3). Requiere df limpio."""
    df = df.copy()
    valid = df[COLS_CLOSURE_PRODUCT].notna()
    df["pts_dispositivo_tiers"] = valid.sum(axis=1) * PTS_DISPOSITIVO_POR_FUENTE
    df["_tiers_texto"] = valid.apply(_describe_tiers, axis=1)
    return df


def _describe_tiers(valid_row: pd.Series) -> str:
    n = int(valid_row.sum())
    faltan = [CLOSURE_SHORT_NAMES[c] for c in COLS_CLOSURE_PRODUCT if not valid_row[c]]
    texto = f"AP/AQ/AR: {n} de 3 válidos"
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
            "_just_disp_aw", "justificacion_sintoma", "justificacion_solucion"]
    df[cols] = df.apply(pick, axis=1) if len(df) else pd.DataFrame(columns=cols)
    return df


def compute_totals(df: pd.DataFrame) -> pd.DataFrame:
    """score_total = score_dispositivo + score_sintoma + score_solucion; arma columnas finales."""
    df = df.copy()
    aw_pts = df["dispositivo_en_aw"].astype(bool) * PTS_DISPOSITIVO_POR_FUENTE
    df["score_dispositivo"] = (df["pts_dispositivo_tiers"] + aw_pts).astype(int)
    df["score_sintoma"] = df["sintoma_cumple"].astype(bool) * PTS_SINTOMA
    df["score_solucion"] = df["solucion_cumple"].astype(bool) * PTS_SOLUCION
    df["score_total"] = df["score_dispositivo"] + df["score_sintoma"] + df["score_solucion"]

    df["justificacion_dispositivo"] = df["_tiers_texto"] + " AW: " + df["_just_disp_aw"].astype(str)
    df["Dispositivo"] = df[COL_CI].fillna("")

    return df.drop(columns=["_tiers_texto", "_just_disp_aw"])
