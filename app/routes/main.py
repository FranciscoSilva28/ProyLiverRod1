"""Página principal y recursos estáticos generados."""

from functools import lru_cache

from flask import Blueprint, Response, render_template
from plotly.offline import get_plotlyjs

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/health")
def health():
    return {"status": "ok"}


@lru_cache(maxsize=1)
def _plotly_js() -> str:
    return get_plotlyjs()


@bp.get("/vendor/plotly.min.js")
def plotly_js():
    """plotly.js incluido en el paquete de Python: misma versión que genera las figuras, sin CDN."""
    return Response(_plotly_js(), mimetype="application/javascript",
                    headers={"Cache-Control": "public, max-age=86400"})
