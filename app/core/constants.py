"""Columnas, valores inválidos y puntajes definidos en CLAUDE.md.

Las columnas se leen SIEMPRE por nombre de encabezado, nunca por índice.
"""

# --- Columnas de entrada -------------------------------------------------------

COL_INCIDENT = "IncidentNumber"
COL_SUMMARY = "Summary"  # ⚠️ uso por definir (pendiente #8)
COL_PRIORIDAD = "PRIORIDAD"
COL_PRIORITY = "Priority"

# Categorización al abrir (contexto para Síntoma)
COLS_CATEGORIZATION = ["CategorizationTier1", "CategorizationTier2", "CategorizationTier3"]  # AF/AG/AH

# Resolución (contexto para Solución)
COLS_RESOLUTION = ["ResolutionCategoryTier1", "ResolutionCategoryTier2", "ResolutionCategoryTier3"]  # AM/AN/AO

# Producto al cierre (CI — fuentes 1-3 de Dispositivo)
COLS_CLOSURE_PRODUCT = [
    "ClosureProductCategoryTier1",  # AP
    "ClosureProductCategoryTier2",  # AQ
    "ClosureProductCategoryTier3",  # AR
]
COL_CI = "ClosureProductCategoryTier3"  # AR — columna "Dispositivo" del Excel de salida

COL_RESOLUCION = "RESOLUCION"  # AW — columna principal

# Solo para dashboards y chat
COLS_DASHBOARD = ["AssignedSupportOrganization", "AssignedGroup", "LastResolvedDate"]

COLS_TIER = COLS_CATEGORIZATION + COLS_RESOLUTION + COLS_CLOSURE_PRODUCT

COLS_TO_READ = [
    COL_INCIDENT,
    COL_SUMMARY,
    COL_PRIORIDAD,
    COL_PRIORITY,
    *COLS_TIER,
    COL_RESOLUCION,
    *COLS_DASHBOARD,
]

# --- Valores inválidos (se tratan como dato faltante) -----------------------------

INVALID_VALUES = {"SIN DATOS", "IMOD", "PENDIENTE", "", "NONE", "NAN"}
FORMULA_PREFIX = "="

# --- Scoring ----------------------------------------------------------------------

PTS_DISPOSITIVO_POR_FUENTE = 5  # AP, AQ, AR, AW → máx. 20
PTS_SINTOMA = 30
PTS_SOLUCION = 50

JUSTIFICACION_AW_VACIO = "AW sin contenido válido"

# --- Excel de salida (orden exacto) ------------------------------------------------

OUTPUT_COLUMNS = [
    "IncidentNumber",
    "Dispositivo",
    "score_total",
    "score_dispositivo",
    "score_sintoma",
    "score_solucion",
    "justificacion_dispositivo",
    "justificacion_sintoma",
    "justificacion_solucion",
]
