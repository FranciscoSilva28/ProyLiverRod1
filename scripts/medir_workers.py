"""Mide cuántos tickets por minuto evalúa Gemini según el número de workers y el tamaño de lote.

Cada ronda dura 1 minuto: varios workers envían lotes a la vez, sin reintentos y sin pasar del límite
de solicitudes por minuto. Entre rondas hay una pausa para que se libere esa cuota.

Uso (desde la raíz del proyecto, con el venv activo):

    python scripts/medir_workers.py                      # rondas por defecto (~9 min)
    python scripts/medir_workers.py --rondas 1x10 5x49   # workers x tickets por lote

Usa los tickets anonimizados, repetidos con IDs distintos. También calcula el kappa contra las
etiquetas manuales, para ver si la calidad cambia con lotes más grandes.
Salida: tabla en consola + Excel en data/calibracion/ (Rondas, Llamadas).
"""

import argparse
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.services import evaluator  # noqa: E402
from scripts.calibrar_aw import DIMENSIONES, OUT_DIR, cargar_etiquetas, construir_payloads, metricas  # noqa: E402

RONDAS = ["1x10", "3x10", "1x49", "3x49", "5x49"]


def _ronda(texto: str) -> tuple[int, int]:
    """'3x10' → (3 workers, 10 tickets por lote)."""
    try:
        workers, lote = (int(n) for n in texto.lower().split("x"))
    except ValueError:
        workers = lote = 0
    if workers < 1 or lote < 1:
        raise argparse.ArgumentTypeError(f"{texto!r} no es válido; usa workers x lote, por ejemplo 3x10")
    return workers, lote


class Cola:
    """Entrega lotes a los workers; deja de hacerlo al acabar el tiempo o llegar al límite de solicitudes."""

    def __init__(self, payloads: list[dict], lote: int, rpm: int, fin: float, reloj=time.perf_counter):
        self.payloads, self.lote, self.rpm, self.fin, self.reloj = payloads, lote, rpm, fin, reloj
        self.origen: dict[str, int] = {}  # ID de prueba → posición del ticket original
        self.enviadas = 0
        self._lock = threading.Lock()

    def siguiente(self) -> list[dict] | None:
        with self._lock:
            if self.enviadas >= self.rpm or self.reloj() >= self.fin:
                return None
            self.enviadas += 1
            tickets = []
            for _ in range(self.lote):
                n = len(self.origen)
                incidente = f"INC{900000000000 + n}"
                self.origen[incidente] = n % len(self.payloads)
                tickets.append({**self.payloads[n % len(self.payloads)], "incident_number": incidente})
            return tickets


def correr_ronda(fn, payloads: list[dict], workers: int, lote: int, rpm: int, duracion: float = 60):
    """Devuelve (llamadas, evaluaciones); evaluaciones = [(posición del ticket original, EvaluacionTicket)]."""
    inicio = time.perf_counter()
    cola = Cola(payloads, lote, rpm, inicio + duracion)
    llamadas, evaluaciones, lock = [], [], threading.Lock()

    def trabajar():
        while (tickets := cola.siguiente()) is not None:
            t0 = time.perf_counter()
            fila = {"workers": workers, "lote": lote, "inicio_s": round(t0 - inicio, 1), "evaluados": 0}
            resultados = []
            try:
                r = fn(tickets)
                esperados = {t["incident_number"] for t in tickets}
                resultados = list({x.incident_number: x for x in r.resultados if x.incident_number in esperados}.values())
                fila.update(evaluados=len(resultados), tokens_entrada=r.meta.get("tokens_entrada"),
                            tokens_salida=r.meta.get("tokens_salida"))
            except Exception as e:  # la medición sigue: el error es parte del resultado
                fila["error"] = str(getattr(e, "code", None) or type(e).__name__)
                fila["detalle"] = str(e)[:300]
            t1 = time.perf_counter()
            fila.update(segundos=round(t1 - t0, 1), dentro_del_minuto=t1 - inicio <= duracion)
            with lock:
                llamadas.append(fila)
                evaluaciones.extend((cola.origen[x.incident_number], x) for x in resultados)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for f in [pool.submit(trabajar) for _ in range(workers)]:
            f.result()
    return llamadas, evaluaciones


def resumir(llamadas: list[dict], evaluaciones: list, etq: pd.DataFrame) -> dict:
    """Una fila por ronda. Solo cuentan como tickets por minuto las respuestas recibidas dentro del minuto."""
    ok = [c for c in llamadas if "error" not in c]
    errores = [c["error"] for c in llamadas if "error" in c]
    fila = {
        "workers": llamadas[0]["workers"], "lote": llamadas[0]["lote"],
        "tickets_por_min": sum(c["evaluados"] for c in ok if c["dentro_del_minuto"]),
        "solicitudes": len(llamadas), "error_429": errores.count("429"), "error_503": errores.count("503"),
        "otros_errores": sum(e not in ("429", "503") for e in errores),
        "s_por_llamada": round(sum(c["segundos"] for c in ok) / len(ok), 1) if ok else None,
        "tokens_entrada": sum(c.get("tokens_entrada") or 0 for c in ok),
        "tokens_salida": sum(c.get("tokens_salida") or 0 for c in ok),
    }
    for etiqueta, (campo, _) in DIMENSIONES.items():
        humano = pd.Series([etq[f"h_{campo}"].iloc[i] for i, _ in evaluaciones], dtype=bool)
        modelo = pd.Series([getattr(x, campo) for _, x in evaluaciones], dtype=bool)
        fila[f"kappa_{etiqueta.lower()}"] = metricas(humano, modelo)["kappa"] if evaluaciones else None
    return fila


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivo", nargs="?", default=str(ROOT / "data" / "evaluacionAWmanual_anon.ods"))
    ap.add_argument("--contexto", default=str(OUT_DIR / "contexto_anon.parquet"))
    ap.add_argument("--modelo", default="gemini-3.5-flash-lite")
    ap.add_argument("--rondas", nargs="+", type=_ronda, default=[_ronda(r) for r in RONDAS], metavar="WxL")
    ap.add_argument("--rpm", type=int, default=15, help="máximo de solicitudes por ronda (límite gratuito: 15)")
    ap.add_argument("--pausa", type=int, default=65, help="segundos entre rondas")
    args = ap.parse_args()

    app = create_app()
    cfg = app.config
    if not cfg["GEMINI_ENABLED"]:
        raise SystemExit("Gemini no está configurado: define GCP_PROJECT o GEMINI_API_KEY en .env")
    if not cfg["GCP_PROJECT"] and "anon" not in Path(args.archivo).stem:
        raise SystemExit("Con GEMINI_API_KEY solo se permiten archivos anonimizados (nombre con 'anon').")
    cfg.update(GEMINI_MODEL=args.modelo, EVALUATOR_BACKEND="gemini")

    etq = cargar_etiquetas(Path(args.archivo))
    payloads = construir_payloads(etq, Path(args.contexto))
    print(f"Modelo: {args.modelo} · {len(args.rondas)} rondas · máximo {args.rpm * len(args.rondas)} solicitudes")

    filas, todas = [], []
    with app.app_context():
        fn = evaluator.batch_fn(cfg)
        for n, (workers, lote) in enumerate(args.rondas):
            if n:
                print(f"  pausa de {args.pausa} s…", flush=True)
                time.sleep(args.pausa)
            print(f"Ronda {n + 1}/{len(args.rondas)}: {workers} workers, lotes de {lote}", flush=True)
            llamadas, evaluaciones = correr_ronda(fn, payloads, workers, lote, args.rpm)
            filas.append(resumir(llamadas, evaluaciones, etq))
            todas += [{"ronda": n + 1, **c} for c in llamadas]
            f = filas[-1]
            print(f"  {f['tickets_por_min']} tickets en el minuto · {f['solicitudes']} solicitudes · "
                  f"429: {f['error_429']} · 503: {f['error_503']} · otros: {f['otros_errores']}", flush=True)

    tabla = pd.DataFrame(filas)
    print("\n" + tabla.to_string(index=False, na_rep="-"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"workers_{datetime.now():%Y%m%d-%H%M}.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        tabla.to_excel(w, sheet_name="Rondas", index=False)
        pd.DataFrame(todas).to_excel(w, sheet_name="Llamadas", index=False)
    print(f"\nReporte: {out}")


if __name__ == "__main__":
    main()
