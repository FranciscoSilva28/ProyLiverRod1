"""Lectura del Excel de entrada: solo columnas relevantes, por nombre de encabezado."""

from pathlib import Path

import pandas as pd

from app.core.constants import COLS_TO_READ, ENGINES


class InvalidInputFile(ValueError):
    """El archivo no tiene el formato o las columnas esperadas."""


def read_tickets(source, filename: str | None = None) -> pd.DataFrame:
    """Lee el archivo original completo y devuelve solo COLS_TO_READ, todo como texto.

    `source` puede ser una ruta o un objeto tipo archivo (p. ej. el upload de Flask);
    en ese caso `filename` indica la extensión.
    """
    name = filename or str(source)
    ext = Path(name).suffix.lower()
    if ext not in ENGINES:
        raise InvalidInputFile(f"Formato no soportado: '{ext}'. Usa {', '.join(ENGINES)}.")

    wanted = set(COLS_TO_READ)
    df = pd.read_excel(
        source,
        engine=ENGINES[ext],
        sheet_name=0,
        dtype=str,
        usecols=lambda col: str(col).strip() in wanted,
    )
    df.columns = [str(c).strip() for c in df.columns]

    missing = [c for c in COLS_TO_READ if c not in df.columns]
    if missing:
        raise InvalidInputFile(f"Faltan columnas requeridas en el archivo: {', '.join(missing)}")

    return df[COLS_TO_READ]
