import pandas as pd
import pytest

from app.core.constants import COLS_TO_READ
from app.services.cleaning import clean, is_valid, is_valid_aw


@pytest.mark.parametrize("value", [None, float("nan"), pd.NA, "", "  ", "SIN DATOS", "sin datos", "SIN  DATOS", " Sin\tDatos ", "IMOD", "PENDIENTE", "=CONCATENATE(A1,B1)"])
def test_invalid_values(value):
    assert not is_valid(value)


@pytest.mark.parametrize("value", ["HARDWARE", "TERMINAL POS 4690", "Se reinició el equipo"])
def test_valid_values(value):
    assert is_valid(value)


@pytest.mark.parametrize("value", [".", " - ", "...", None, "PRUEBA "])
def test_aw_without_content(value):
    # "PRUEBA " sí tiene contenido: lo evalúa Gemini (decisión: tickets de prueba se evalúan normal)
    assert is_valid_aw(value) is (value == "PRUEBA ")


def make_df(**overrides) -> pd.DataFrame:
    row = {c: "X" for c in COLS_TO_READ}
    row.update({"IncidentNumber": " INC1 ", "LastResolvedDate": "05/07/2026, 12:05:22 PM", "RESOLUCION": "Se cambió el cargador"})
    row.update(overrides)
    return pd.DataFrame([row])


def test_clean_normalizes_tiers_and_flags_aw():
    df = clean(make_df(ClosureProductCategoryTier1="Hardware ", ClosureProductCategoryTier3="SIN DATOS"))
    assert df.loc[0, "IncidentNumber"] == "INC1"
    assert df.loc[0, "ClosureProductCategoryTier1"] == "HARDWARE"
    assert pd.isna(df.loc[0, "ClosureProductCategoryTier3"])
    assert bool(df.loc[0, "aw_valido"]) is True


def test_clean_parses_dates_month_first():
    df = clean(make_df(LastResolvedDate="05/07/2026, 12:05:22 PM"))
    assert df.loc[0, "LastResolvedDate"] == pd.Timestamp("2026-05-07 12:05:22")


def test_clean_parses_iso_dates_and_nulls():
    df = clean(pd.concat([make_df(LastResolvedDate="2026-05-07 12:05:22"), make_df(LastResolvedDate=None)]).reset_index(drop=True))
    assert df.loc[0, "LastResolvedDate"] == pd.Timestamp("2026-05-07 12:05:22")
    assert pd.isna(df.loc[1, "LastResolvedDate"])
