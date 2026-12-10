"""Carga del Excel, procesamiento asíncrono, progreso (SSE), dashboards y descargas."""

import io
import json
import time
from pathlib import Path

from flask import Blueprint, Response, current_app, jsonify, request, send_file, session, stream_with_context

from app.core.constants import ENGINES
from app.services import charts, jobs, pdf_report, report_data, storage
from app.services.excel_writer import build_output_excel

bp = Blueprint("analysis", __name__)


def _current_df():
    sid = session.get("session_id")
    return storage.load_dataframe(sid) if sid else None


@bp.post("/upload")
def upload():
    """Recibe el archivo, genera session_id y arranca el job asíncrono."""
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify(error="No se recibió ningún archivo."), 400
    ext = Path(file.filename).suffix.lower()
    if ext not in ENGINES:
        return jsonify(error=f"Formato no soportado. Usa {', '.join(ENGINES)}."), 400

    sid = storage.new_session_id()
    path = storage.save_upload(sid, file, ext)
    session["session_id"] = sid  # sin historial: un análisis nuevo reemplaza al anterior
    jobs.start_analysis(current_app._get_current_object(), sid, path)
    return jsonify(session_id=sid), 202


@bp.get("/progress")
def progress():
    """Stream SSE con el estado del job hasta que termina."""
    sid = session.get("session_id")

    @stream_with_context
    def stream():
        while True:
            p = jobs.get_progress(sid) if sid else None
            if p is None:
                yield f"data: {json.dumps({'estado': 'sin_analisis'})}\n\n"
                return
            yield f"data: {json.dumps(p)}\n\n"
            if p["estado"] in ("completo", "error"):
                return
            time.sleep(0.5)

    return Response(stream(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache"})


@bp.get("/results")
def results():
    """KPIs, figuras Plotly y tabla Top 10 del análisis actual. `?vista=cerrados|abiertos`."""
    df = _current_df()
    if df is None:
        return jsonify(error="No hay análisis disponible."), 404
    vista = request.args.get("vista", "cerrados")
    if vista not in charts.VISTAS:
        return jsonify(error=f"Vista no válida. Usa: {', '.join(charts.VISTAS)}."), 400
    data = charts.build_all(df, vista)
    data["modo_ia"] = report_data.modo_ia(df)
    return jsonify(data)


@bp.get("/download/excel")
def download_excel():
    """Genera el Excel de salida (9 columnas) desde el .parquet."""
    df = _current_df()
    if df is None:
        return jsonify(error="No hay análisis disponible."), 404
    return send_file(
        build_output_excel(df),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="scores_tickets.xlsx",
    )


@bp.get("/download/pdf")
def download_pdf():
    """Genera el reporte en el servidor desde el .parquet (sin llamar a la IA) y lo descarga."""
    df = _current_df()
    if df is None:
        return jsonify(error="No hay análisis disponible."), 404
    try:
        pdf = pdf_report.build_pdf(df)
    except report_data.ReporteVacio as e:
        return jsonify(error=str(e)), 422
    except pdf_report.PdfError:
        current_app.logger.exception("No se pudo generar el reporte PDF")
        return jsonify(error="No se pudo generar el reporte PDF. Inténtalo de nuevo."), 500
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", as_attachment=True,
                     download_name="reporte_tickets.pdf")
