"""Generación del Excel de salida (10 columnas, ver OUTPUT_COLUMNS).

Incluye todos los tickets; los no cerrados van con scores vacíos y justificación 'No evaluado'."""

import io

import pandas as pd

from app.core.constants import OUTPUT_COLUMNS


def build_output_excel(df: pd.DataFrame) -> io.BytesIO:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df[OUTPUT_COLUMNS].to_excel(writer, index=False, sheet_name="Scores")
        ws = writer.sheets["Scores"]
        ws.freeze_panes = "A2"
        widths = {"A": 20, "B": 14, "C": 28, "D": 12, "E": 18, "F": 14, "G": 15, "H": 60, "I": 60, "J": 60}
        for col, width in widths.items():
            ws.column_dimensions[col].width = width
    buffer.seek(0)
    return buffer
