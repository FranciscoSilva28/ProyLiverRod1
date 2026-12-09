"""Scoring determinista (Python): Tiers de cada dimensión, AW vacío y score_total.

Cada dimensión = 3 Tiers puntuados por Python + 1 fuente AW evaluada por Gemini:

    Dispositivo (20) = AP 5 + AQ 5 + AR 5 + AW 5
    Síntoma     (30) = AF 5 + AG 5 + AH 5 + AW 15
    Solución    (50) = AM 9 + AN 9 + AO 9 + AW 23

Solo los tickets Cerrado/Resuelto (`evaluable`) reciben score; el resto queda vacío.

Flujo:
    df = score_tiers(clean(df))
    df = apply_ai_results(df, resultados)   # resultados de Gemini solo para requiere_ia(df)
    df = compute_totals(df)
"""

from dataclasses import dataclass

import pandas as pd

from app.core.constants import (
    CATEGORIZATION_SHORT_NAMES,
    CLOSURE_SHORT_NAMES,
    COL_CI,
    COL_INCIDENT,
    COL_RESOLUCION,
    COL_STATUS,
    JUSTIFICACION_AW_VACIO,
    JUSTIFICACION_NO_EVALUABLE,
    PTS_DISPOSITIVO_POR_FUENTE,
    PTS_SINTOMA_AW,
    PTS_SINTOMA_POR_TIER,
    PTS_SOLUCION_AW,
    PTS_SOLUCION_POR_TIER,
    RESOLUTION_SHORT_NAMES,
)
from app.core.schemas import EvaluacionTicket


@dataclass(frozen=True)
class Dimension:
    nombre: str              # sufijo de columnas: score_<nombre>, justificacion_<nombre>
    tiers: dict[str, str]    # encabezado → nivel (Tier1, Tier2, Tier3)
    pts_tier: int
    campo_ia: str            # booleano de EvaluacionTicket
    pts_aw: int


DIMENSIONES = [
    Dimension("dispositivo", CLOSURE_SHORT_NAMES, PTS_DISPOSITIVO_POR_FUENTE, "dispositivo_en_aw", PTS_DISPOSITIVO_POR_FUENTE),
    Dimension("sintoma", CATEGORIZATION_SHORT_NAMES, PTS_SINTOMA_POR_TIER, "sintoma_cumple", PTS_SINTOMA_AW),
    Dimension("solucion", RESOLUTION_SHORT_NAMES, PTS_SOLUCION_POR_TIER, "solucion_cumple", PTS_SOLUCION_AW),
]


class MissingEvaluations(ValueError):
    """Gemini no devolvió evaluación para algunos tickets con AW válido."""

    def __init__(self, incident_numbers: list[str]):
        self.incident_numbers = incident_numbers
        super().__init__(f"Faltan evaluaciones para {len(incident_numbers)} tickets")


def score_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """Puntos por Tiers válidos de cada dimensión (Python, sin IA). Requiere df limpio."""
    df = df.copy()
    for d in DIMENSIONES:
        valid = df[list(d.tiers)].notna()
        df[f"pts_{d.nombre}_tiers"] = valid.sum(axis=1) * d.pts_tier
        df[f"_{d.nombre}_texto"] = valid.apply(_describe, axis=1, args=(d.tiers,))
    return df


def _describe(valid_row: pd.Series, nombres: dict[str, str]) -> str:
    """Ej.: 'CategorizationTier: 1 de 3 válidos (sin dato: Tier2, Tier3).'"""
    n = int(valid_row.sum())
    faltan = [nombres[c] for c in nombres if not valid_row[c]]
    grupo = next(iter(nombres)).rstrip("123")  # 'CategorizationTier1' → 'CategorizationTier'
    texto = f"{grupo}: {n} de {len(nombres)} válidos"
    return texto + (f" (sin dato: {', '.join(faltan)})." if faltan else ".")


def apply_ai_results(df: pd.DataFrame, resultados: list[EvaluacionTicket]) -> pd.DataFrame:
    """Combina las evaluaciones de Gemini con el df; AW inválido recibe False y justificación fija.

    Solo se esperan resultados para `evaluable & aw_valido` (ver `requiere_ia`)."""
    df = df.copy()
    by_id = {r.incident_number.strip(): r for r in resultados}

    pending = df.loc[requiere_ia(df), COL_INCIDENT]
    missing = [i for i in pending if i not in by_id]
    if missing:
        raise MissingEvaluations(missing)

    def pick(row: pd.Series) -> pd.Series:
        if not (row["evaluable"] and row["aw_valido"]):  # no evaluables: compute_totals los sobrescribe
            return pd.Series([False] * len(DIMENSIONES) + [JUSTIFICACION_AW_VACIO] * len(DIMENSIONES))
        r = by_id[row[COL_INCIDENT]]
        return pd.Series([getattr(r, d.campo_ia) for d in DIMENSIONES]
                         + [getattr(r, f"justificacion_{d.nombre}") for d in DIMENSIONES])

    cols = [d.campo_ia for d in DIMENSIONES] + [f"_{d.nombre}_aw" for d in DIMENSIONES]
    df[cols] = df.apply(pick, axis=1) if len(df) else pd.DataFrame(columns=cols)
    return df


def compute_totals(df: pd.DataFrame) -> pd.DataFrame:
    """score_<dim> = Tiers + AW; score_total = suma; justificacion_<dim> = Tiers + ' RESOLUCION: ' + Gemini.

    Tickets no evaluables (no cerrados): scores vacíos (<NA>, quedan fuera de todo promedio) y
    justificación 'No evaluado: ticket en estado …'.
    """
    df = df.copy()
    no_eval = ~df["evaluable"]
    texto_no_eval = df[COL_STATUS].fillna("SIN STATUS").astype(str).map(
        lambda s: JUSTIFICACION_NO_EVALUABLE.format(status=s))
    temporales = []
    for d in DIMENSIONES:
        aw_pts = df[d.campo_ia].astype(bool) * d.pts_aw
        score = (df[f"pts_{d.nombre}_tiers"] + aw_pts).astype("Int64")
        score[no_eval] = pd.NA
        df[f"score_{d.nombre}"] = score
        just = df[f"_{d.nombre}_texto"] + f" {COL_RESOLUCION}: " + df[f"_{d.nombre}_aw"].astype(str)
        df[f"justificacion_{d.nombre}"] = just.where(~no_eval, texto_no_eval)
        df.loc[no_eval, d.campo_ia] = False
        temporales += [f"_{d.nombre}_texto", f"_{d.nombre}_aw"]

    df["score_total"] = sum(df[f"score_{d.nombre}"] for d in DIMENSIONES)
    df["Dispositivo"] = df[COL_CI].fillna("")
    return df.drop(columns=temporales)


def requiere_ia(df: pd.DataFrame) -> pd.Series:
    """Tickets que van a Gemini: cerrados/resueltos con AW válido."""
    return df["evaluable"] & df["aw_valido"]
