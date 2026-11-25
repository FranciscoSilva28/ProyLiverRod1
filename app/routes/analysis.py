"""Carga del Excel, procesamiento asíncrono, progreso (SSE), dashboards y descargas."""

from flask import Blueprint

bp = Blueprint("analysis", __name__)


@bp.post("/upload")
def upload():
    """Recibe el .xlsx (o una signed URL de Cloud Storage), genera session_id y arranca el job."""
    raise NotImplementedError


@bp.get("/progress")
def progress():
    """Stream SSE con tickets procesados / total."""
    raise NotImplementedError


@bp.get("/charts")
def charts():
    """Devuelve las figuras Plotly (JSON) del análisis actual."""
    raise NotImplementedError


@bp.get("/download/excel")
def download_excel():
    """Lee el .parquet de Cloud Storage y genera el Excel de salida (9 columnas)."""
    raise NotImplementedError


@bp.get("/download/pdf")
def download_pdf():
    """⚠️ Pendiente de plantilla del líder."""
    raise NotImplementedError
