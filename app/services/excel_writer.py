"""Generación del Excel de salida (9 columnas, ver OUTPUT_COLUMNS)."""

import io

import pandas as pd


def build_output_excel(df: pd.DataFrame) -> io.BytesIO:
    raise NotImplementedError
