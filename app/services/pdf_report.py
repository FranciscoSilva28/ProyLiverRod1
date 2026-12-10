"""Reporte PDF: plantilla HTML + Chrome/Chromium sin ventana, ejecutado en el SERVIDOR.

El navegador del usuario no interviene: recibe el archivo ya generado. Las figuras son las mismas de la
web; plotly.js las dibuja como vectores dentro de la página. No se usa la red: fuentes, logos y plotly.js
son locales y Chrome corre con la resolución de nombres bloqueada (los datos no salen del servidor).
"""

import os
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from flask import current_app, render_template
from plotly.offline import get_plotlyjs

from app.services import report_data

HORA_CDMX = timezone(timedelta(hours=-6))  # sin horario de verano desde 2022; Cloud Run corre en UTC
_chrome_lock = threading.Lock()  # un Chrome a la vez: cada uno usa cientos de MB

CANDIDATOS = ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge")
RUTAS_WINDOWS = ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")


class PdfError(RuntimeError):
    """No se pudo generar el PDF (falta Chrome o falló la conversión)."""


def find_chrome() -> str:
    """CHROME_PATH si está definido; si no, el primer Chrome/Chromium/Edge instalado en el servidor."""
    configurado = current_app.config["CHROME_PATH"]
    if configurado:
        if Path(configurado).is_file():
            return configurado
        raise PdfError(f"CHROME_PATH no existe: {configurado}")
    for nombre in CANDIDATOS:
        if ruta := shutil.which(nombre):
            return ruta
    bases = [os.environ[b] for b in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(b)]
    for sufijo in RUTAS_WINDOWS:
        for base in bases:
            if (ruta := Path(base) / sufijo).is_file():
                return str(ruta)
    raise PdfError("El servidor no tiene Chrome, Chromium ni Edge.")


def render_html(df: pd.DataFrame) -> str:
    return render_template(
        "report/report.html",
        r=report_data.build(df),
        fecha=datetime.now(HORA_CDMX).strftime("%d/%m/%Y %H:%M"),
        static_uri=Path(current_app.static_folder).resolve().as_uri(),
        plotly_js=get_plotlyjs(),
    )


def html_to_pdf(html: str) -> bytes:
    chrome = find_chrome()
    # ignore_cleanup_errors: en Windows Chrome puede tardar en soltar su perfil temporal
    with _chrome_lock, tempfile.TemporaryDirectory(prefix="reporte_", ignore_cleanup_errors=True) as tmp:
        origen, destino = Path(tmp) / "reporte.html", Path(tmp) / "reporte.pdf"
        origen.write_text(html, encoding="utf-8")
        args = [
            chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
            "--disable-dev-shm-usage", "--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND",
            f"--user-data-dir={Path(tmp) / 'perfil'}", "--no-pdf-header-footer", "--virtual-time-budget=15000",
            f"--print-to-pdf={destino}", origen.as_uri(),
        ]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            args.insert(1, "--no-sandbox")  # Chrome no arranca como root (contenedor) con su sandbox
        try:
            proceso = subprocess.run(args, capture_output=True, timeout=current_app.config["PDF_TIMEOUT"])
        except (OSError, subprocess.TimeoutExpired) as e:
            raise PdfError(f"Chrome no pudo generar el PDF: {type(e).__name__}") from e
        contenido = destino.read_bytes() if destino.exists() else b""
        if not contenido.startswith(b"%PDF"):
            raise PdfError(f"Chrome terminó sin PDF (código {proceso.returncode}): "
                           f"{proceso.stderr.decode(errors='replace')[-300:]}")
        return contenido


def build_pdf(df: pd.DataFrame) -> bytes:
    return html_to_pdf(render_html(df))
