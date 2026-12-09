"""Columnas, valores inválidos y puntajes definidos en CLAUDE.md.

Las columnas se leen SIEMPRE por nombre de encabezado, nunca por índice.
"""

# --- Columnas de entrada -------------------------------------------------------

COL_INCIDENT = "IncidentNumber"
COL_SUMMARY = "Summary"  # uso por definir (pendiente #8)
COL_PRIORIDAD = "PRIORIDAD"
COL_PRIORITY = "Priority"

# Categorización al abrir (fuentes 1-3 de Síntoma)
COLS_CATEGORIZATION = ["CategorizationTier1", "CategorizationTier2", "CategorizationTier3"]  # AF/AG/AH

# Resolución (fuentes 1-3 de Solución)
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
COL_LAST_RESOLVED = "LastResolvedDate"  # formato en el export: "05/07/2026, 12:05:22 PM" (MM/DD/YYYY)
COL_STATUS = "Status"  # solo STATUS_EVALUABLES reciben score (ver Scoring)
COLS_DASHBOARD = ["AssignedSupportOrganization", "AssignedGroup", COL_LAST_RESOLVED, COL_STATUS]
LAST_RESOLVED_FORMAT = "%m/%d/%Y, %I:%M:%S %p"

# Formatos de archivo aceptados → engine de pandas
ENGINES = {".xlsx": "openpyxl", ".ods": "odf"}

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
PTS_SINTOMA_POR_TIER = 5        # AF, AG, AH (Python) → máx. 15
PTS_SINTOMA_AW = 15             # AW describe el síntoma (Gemini)
PTS_SINTOMA = PTS_SINTOMA_POR_TIER * 3 + PTS_SINTOMA_AW  # 30
PTS_SOLUCION_POR_TIER = 9       # AM, AN, AO (Python) → máx. 27
PTS_SOLUCION_AW = 23            # AW documenta la acción específica (Gemini)
PTS_SOLUCION = PTS_SOLUCION_POR_TIER * 3 + PTS_SOLUCION_AW  # 50

JUSTIFICACION_AW_VACIO = "Sin contenido válido"  # se muestra tras el prefijo "RESOLUCION: "

# Solo los tickets cerrados tienen la solución documentada: el resto (Asignado, Pendiente,
# En curso, Cancelado…) no recibe score ni va a Gemini. Comparación en MAYÚSCULAS.
STATUS_EVALUABLES = {"CERRADO", "RESUELTO"}
JUSTIFICACION_NO_EVALUABLE = "No evaluado: ticket en estado {status}."

# Nivel de cada Tier para las justificaciones. Los textos visibles usan el encabezado del Excel, nunca la
# letra de la columna: la posición puede cambiar entre exports, el encabezado no.
NIVELES = ["Tier1", "Tier2", "Tier3"]
CLOSURE_SHORT_NAMES = dict(zip(COLS_CLOSURE_PRODUCT, NIVELES))
CATEGORIZATION_SHORT_NAMES = dict(zip(COLS_CATEGORIZATION, NIVELES))
RESOLUTION_SHORT_NAMES = dict(zip(COLS_RESOLUTION, NIVELES))

# --- Excel de salida (orden exacto) ------------------------------------------------

OUTPUT_COLUMNS = [
    "IncidentNumber",
    "Status",
    "Dispositivo",
    "score_total",
    "score_dispositivo",
    "score_sintoma",
    "score_solucion",
    "justificacion_dispositivo",
    "justificacion_sintoma",
    "justificacion_solucion",
]
