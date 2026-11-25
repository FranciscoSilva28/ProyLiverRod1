"""Scoring determinista (Python): Dispositivo AP/AQ/AR, AW vacío y score_total."""

import pandas as pd


def score_dispositivo_tiers(df: pd.DataFrame) -> pd.DataFrame:
    """5 pts por cada fuente válida en AP, AQ, AR (fuentes 1-3)."""
    raise NotImplementedError


def apply_ai_results(df: pd.DataFrame, resultados: list) -> pd.DataFrame:
    """Combina EvaluacionTicket con los scores de Python y arma justificacion_dispositivo."""
    raise NotImplementedError


def compute_totals(df: pd.DataFrame) -> pd.DataFrame:
    """score_total = score_dispositivo + score_sintoma + score_solucion."""
    raise NotImplementedError
