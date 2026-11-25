"""Lectura del Excel de entrada: solo columnas relevantes, por nombre de encabezado."""

import pandas as pd


def read_tickets(file) -> pd.DataFrame:
    """Lee el .xlsx original completo y devuelve solo COLS_TO_READ.

    Debe fallar con un mensaje claro si falta alguna columna requerida.
    """
    raise NotImplementedError
