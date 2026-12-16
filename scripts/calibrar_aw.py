"""Calibración del evaluador de AW contra las etiquetas manuales (set de validación).

Corre los tickets etiquetados a mano por el motor elegido (Gemini u Ollama), con el mismo prompt
y schema que la app, y compara dimensión por dimensión.

Uso (desde la raíz del proyecto, con el venv activo):

    python scripts/calibrar_aw.py --motor ollama --modelo qwen3:30b-a3b
    python scripts/calibrar_aw.py --motor gemini --modelo gemini-2.5-flash --lote 25
    python scripts/calibrar_aw.py --motor ollama --limite 5        # prueba rápida con 5 tickets

Formato del archivo de etiquetas (por nombre de encabezado, sin importar acentos/mayúsculas):
    - Id del ticket: primera columna que contenga "ID"
    - Texto de AW: primera columna que contenga "RESOLUCION"
    - Etiquetas Sí/No: columnas "Dispositivo", "Síntoma", "Solución"
    - Justificación humana: la columna "Justificación…" que sigue a cada etiqueta (opcional)

Salida: resumen en consola + Excel en data/calibracion/ (Resumen, Consumo, Discrepancias, Detalle).
Los datos son reales: todo queda en data/ (excluido de git).
"""

import argparse
import glob
import os
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.core.constants import COL_INCIDENT  # noqa: E402
from app.services import evaluator, jobs  # noqa: E402
from app.services.excel_writer import as_literal_text  # noqa: E402

DIMENSIONES = {  # etiqueta en el archivo → campo de EvaluacionTicket
    "DISPOSITIVO": ("dispositivo_en_aw", "justificacion_dispositivo"),
    "SINTOMA": ("sintoma_cumple", "justificacion_sintoma"),
    "SOLUCION": ("solucion_cumple", "justificacion_solucion"),
}
OUT_DIR = ROOT / "data" / "calibracion"


def _norm(texto) -> str:
    """'Síntoma ' → 'SINTOMA'."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.split()).upper()


def _si_no(valor) -> bool | None:
    v = _norm(valor)
    return True if v in {"SI", "S", "TRUE", "1"} else False if v in {"NO", "N", "FALSE", "0"} else None


def cargar_etiquetas(path: Path) -> pd.DataFrame:
    """DataFrame con incident_number, resolucion, h_<campo> (bool) y hj_<campo> (justificación humana)."""
    raw = pd.read_excel(path)
    cols = list(raw.columns)
    norm = [_norm(c) for c in cols]
    try:
        col_id = cols[next(i for i, c in enumerate(norm) if "ID" in c.split() or c.startswith("ID"))]
        col_aw = cols[next(i for i, c in enumerate(norm) if "RESOLUCION" in c)]
    except StopIteration:
        raise SystemExit(f"No encontré las columnas de Id y Resolución en {path.name}: {cols}") from None

    out = pd.DataFrame({
        "incident_number": raw[col_id].astype(str).str.strip(),
        "resolucion": raw[col_aw].astype(str).str.strip(),
    })
    for etiqueta, (campo, _) in DIMENSIONES.items():
        if etiqueta not in norm:
            raise SystemExit(f"Falta la columna de etiqueta {etiqueta.title()!r} en {path.name}")
        i = norm.index(etiqueta)
        out[f"h_{campo}"] = raw[cols[i]].map(_si_no)
        just = next((cols[j] for j in range(i + 1, min(i + 4, len(cols))) if norm[j].startswith("JUSTIFICACION")), None)
        out[f"hj_{campo}"] = raw[just].astype(object).where(raw[just].notna(), "").astype(str) if just else ""
        malos = out[f"h_{campo}"].isna()
        if malos.any():
            raise SystemExit(f"Valores no Sí/No en {etiqueta.title()}: filas {list(out.index[malos] + 2)}")
    return out[out["incident_number"].ne("") & out["resolucion"].ne("")].reset_index(drop=True)


def buscar_contexto(ids: pd.Series, sesiones: Path = ROOT / "data" / "sessions") -> Path | None:
    """Análisis guardado con más tickets de `ids`; si empatan, el más reciente. None si ninguno los tiene.

    No basta el más reciente: puede ser un archivo de prueba sin los tickets etiquetados."""
    mejor, mejor_n = None, 0
    for f in sorted(glob.glob(str(sesiones / "*" / "resultado.parquet")), key=os.path.getmtime, reverse=True):
        n = int(ids.isin(pd.read_parquet(f, columns=[COL_INCIDENT])[COL_INCIDENT]).sum())
        if n > mejor_n:
            mejor, mejor_n = Path(f), n
    return mejor


def construir_payloads(etq: pd.DataFrame, contexto: Path | None) -> list[dict]:
    """Mismo payload que la app (Tiers como contexto); el AW es el texto del archivo etiquetado."""
    ctx = None
    if contexto and contexto.exists():
        ctx = pd.read_parquet(contexto).drop_duplicates(COL_INCIDENT).set_index(COL_INCIDENT, drop=False)
    payloads, sin_ctx = [], 0
    for _, r in etq.iterrows():
        if ctx is not None and r["incident_number"] in ctx.index:
            p = jobs._ticket_payload(ctx.loc[r["incident_number"]])
        else:
            sin_ctx += 1
            p = {"incident_number": r["incident_number"], "categorizacion": [None] * 3,
                 "resolucion_tiers": [None] * 3, "producto_cierre": [None] * 3}
        p["resolucion"] = r["resolucion"]
        payloads.append(p)
    print(f"Contexto de Tiers: {len(etq) - sin_ctx} de {len(etq)} tickets"
          + (f" (de {contexto})" if ctx is not None else " (sin archivo de contexto)"))
    return payloads


def metricas(humano: pd.Series, modelo: pd.Series) -> dict:
    """Coincidencia, kappa de Cohen y aciertos por clase (útil con clases desbalanceadas)."""
    h, m = humano.astype(bool), modelo.astype(bool)
    n = len(h)
    tp, tn = int((h & m).sum()), int((~h & ~m).sum())
    fp, fn = int((~h & m).sum()), int((h & ~m).sum())
    po = (tp + tn) / n if n else 0
    pe = (((tp + fn) * (tp + fp)) + ((tn + fp) * (tn + fn))) / (n * n) if n else 0
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return {
        "tickets": n,
        "coincidencia_%": round(po * 100, 1),
        "kappa": round(kappa, 2),
        "humano_si": tp + fn,
        "si_detectados_%": round(tp / (tp + fn) * 100, 1) if tp + fn else None,
        "humano_no": tn + fp,
        "no_acertados_%": round(tn / (tn + fp) * 100, 1) if tn + fp else None,
        "modelo_si_de_mas": fp,
        "modelo_si_omitidos": fn,
    }


def medir(fn, llamadas: list[dict]):
    """Envuelve la función de evaluación y anota tokens y tiempos de cada llamada (también las fallidas)."""
    def envuelta(tickets):
        t0 = time.perf_counter()
        fila = {"llamada": len(llamadas) + 1, "tickets": len(tickets)}
        llamadas.append(fila)
        try:
            lote = fn(tickets)
        except Exception as e:
            fila.update(error=f"{type(e).__name__}: {e}"[:200], segundos=round(time.perf_counter() - t0, 2))
            raise
        fila.update({k: v for k, v in lote.meta.items() if k != "respuesta_cruda"})
        return lote
    return envuelta


def resumen_consumo(llamadas: list[dict], tickets: int, segundos: float) -> pd.DataFrame:
    """Totales y promedio por ticket evaluado. El tiempo total incluye esperas y reintentos.

    Gemini no informa tiempos de carga, lectura y generación: salen como "n/d". Para comparar motores,
    usar la velocidad de respuesta: tokens de salida entre el tiempo de las llamadas exitosas, sin la carga.
    """
    suma = lambda campo: sum(c.get(campo) or 0 for c in llamadas)  # noqa: E731
    salida, generacion = suma("tokens_salida"), suma("segundos_salida")
    n = max(tickets, 1)
    tiempo = lambda campo: round(suma(campo), 1) if any(campo in c for c in llamadas) else "n/d"  # noqa: E731
    respuesta = sum((c.get("segundos") or 0) - (c.get("segundos_carga") or 0) for c in llamadas if "error" not in c)
    return pd.DataFrame([
        ("Tickets evaluados", tickets, None),
        ("Llamadas al modelo", len(llamadas), None),
        ("Llamadas con error", sum("error" in c for c in llamadas), None),
        ("Tokens de entrada", suma("tokens_entrada"), round(suma("tokens_entrada") / n, 1)),
        ("Tokens de salida", salida, round(salida / n, 1)),
        ("Tokens de razonamiento", suma("tokens_razonamiento"), round(suma("tokens_razonamiento") / n, 1)),
        ("Segundos totales", round(segundos, 1), round(segundos / n, 2)),
        ("Segundos cargando el modelo", tiempo("segundos_carga"), None),
        ("Segundos leyendo la entrada", tiempo("segundos_entrada"), None),
        ("Segundos generando la salida", tiempo("segundos_salida"), None),
        ("Tokens/s solo generando", round(salida / generacion, 1) if generacion else "n/d", None),
        ("Segundos de respuesta (sin carga)", round(respuesta, 1), round(respuesta / n, 2)),
        ("Tokens/s de respuesta (comparable)", round(salida / respuesta, 1) if respuesta > 0 else "n/d", None),
    ], columns=["medida", "total", "por_ticket"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivo", nargs="?", default=str(ROOT / "data" / "evaluacionAWmanual.ods"))
    ap.add_argument("--motor", choices=["gemini", "ollama"], help="por defecto: EVALUATOR_BACKEND o gemini")
    ap.add_argument("--modelo", help="sobrescribe OLLAMA_MODEL / GEMINI_MODEL")
    ap.add_argument("--lote", type=int, help="tickets por llamada (default: 5 ollama, 25 gemini)")
    ap.add_argument("--contexto", help="resultado.parquet para tomar los Tiers (default: el que tenga más tickets del archivo)")
    ap.add_argument("--limite", type=int, help="evaluar solo los primeros N tickets")
    ap.add_argument("--think", choices=["true", "false", "low", "medium", "high"],
                    help="razonamiento en Ollama (default: OLLAMA_THINK; para gpt-oss usa low)")
    args = ap.parse_args()

    app = create_app()
    cfg = app.config
    motor = args.motor or (cfg["EVALUATOR_BACKEND"] if cfg["EVALUATOR_BACKEND"] in ("gemini", "ollama") else "gemini")
    if motor == "gemini" and not cfg["GEMINI_ENABLED"]:
        raise SystemExit("Gemini no está configurado: define GCP_PROJECT o GEMINI_API_KEY en .env")
    clave_modelo = "OLLAMA_MODEL" if motor == "ollama" else "GEMINI_MODEL"
    if args.modelo:
        cfg[clave_modelo] = args.modelo
    if args.think:
        cfg["OLLAMA_THINK"] = args.think
    modelo = cfg[clave_modelo]
    cfg["EVALUATOR_BACKEND"] = motor
    lote = args.lote or (5 if motor == "ollama" else 25)

    etq = cargar_etiquetas(Path(args.archivo))
    if args.limite:
        etq = etq.head(args.limite)
    contexto = Path(args.contexto) if args.contexto else buscar_contexto(etq["incident_number"])
    payloads = construir_payloads(etq, contexto)

    print(f"Motor: {motor} · modelo: {modelo} · {len(payloads)} tickets en lotes de {lote}")
    resultados, llamadas, inicio = [], [], time.time()
    with app.app_context():
        fn = medir(evaluator.batch_fn(cfg), llamadas)
        for i in range(0, len(payloads), lote):
            t0 = time.time()
            resultados += jobs._evaluate_with_retries(payloads[i:i + lote], fn, cfg["MAX_RETRIES"])
            hechos = min(i + lote, len(payloads))
            print(f"  {hechos}/{len(payloads)} tickets · lote en {time.time() - t0:.0f}s", flush=True)
    total_s = time.time() - inicio

    if not resultados:
        raise SystemExit("\n El modelo no devolvió ningún ticket (revisa los errores de arriba: cuota, modelo "
                         "saturado, key inválida, Ollama apagado…). No se generó reporte.")
    por_id = {r.incident_number.strip(): r for r in resultados}
    faltan = [i for i in etq["incident_number"] if i not in por_id]
    if faltan:
        print(f"  El modelo no devolvió {len(faltan)} tickets tras reintentos; se excluyen: {faltan}")
    etq = etq[~etq["incident_number"].isin(faltan)].reset_index(drop=True)
    for campo, just in DIMENSIONES.values():
        etq[f"m_{campo}"] = [getattr(por_id[i], campo) for i in etq["incident_number"]]
        etq[f"mj_{campo}"] = [getattr(por_id[i], just) for i in etq["incident_number"]]

    resumen = pd.DataFrame(
        [{"dimension": e.title(), **metricas(etq[f"h_{c}"], etq[f"m_{c}"])} for e, (c, _) in DIMENSIONES.items()]
    )
    seg_ticket = total_s / max(len(payloads), 1)
    print(f"\nTiempo: {total_s:.0f}s ({seg_ticket:.1f}s por ticket) → "
          f"estimado para 63,000 tickets: {seg_ticket * 63000 / 3600:.1f} h con 1 worker")
    print(resumen.to_string(index=False))
    consumo = resumen_consumo(llamadas, len(etq), total_s)
    print("\nConsumo:")
    print(consumo.to_string(index=False, na_rep=""))
    if faltan:
        print(f"RESULTADO PARCIAL: {len(etq)} de {len(payloads)} tickets. No usar para comparar; vuelve a correr.")

    filas = []
    for _, r in etq.iterrows():
        for e, (c, _) in DIMENSIONES.items():
            filas.append({
                "IncidentNumber": r["incident_number"], "dimension": e.title(),
                "humano": "Sí" if r[f"h_{c}"] else "No", "modelo": "Sí" if r[f"m_{c}"] else "No",
                "coincide": r[f"h_{c}"] == r[f"m_{c}"],
                "justificacion_humano": r[f"hj_{c}"], "justificacion_modelo": r[f"mj_{c}"],
                "AW": r["resolucion"],
            })
    detalle = pd.DataFrame(filas)
    discrepancias = detalle[~detalle["coincide"]]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    nombre_modelo = "".join(ch if ch.isalnum() or ch in "-." else "_" for ch in modelo)
    out = OUT_DIR / f"calibracion_{motor}_{nombre_modelo}_{datetime.now():%Y%m%d-%H%M}.xlsx"
    info = pd.DataFrame({"campo": ["motor", "modelo", "tickets", "segundos_total", "segundos_por_ticket", "archivo", "tickets_por_lote"],
                         "valor": [motor, modelo, len(etq), round(total_s), round(seg_ticket, 1), str(args.archivo), lote]})
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        resumen.to_excel(w, sheet_name="Resumen", index=False)
        info.to_excel(w, sheet_name="Resumen", index=False, startrow=len(resumen) + 3)
        consumo.to_excel(w, sheet_name="Consumo", index=False)
        pd.DataFrame(llamadas).to_excel(w, sheet_name="Consumo", index=False, startrow=len(consumo) + 3)
        discrepancias.to_excel(w, sheet_name="Discrepancias", index=False)
        detalle.to_excel(w, sheet_name="Detalle", index=False)
        for ws in (w.sheets["Discrepancias"], w.sheets["Detalle"]):
            as_literal_text(ws)  # AW que empieza con '===' no debe guardarse como fórmula
            for col, width in {"A": 20, "B": 13, "C": 9, "D": 9, "E": 10, "F": 50, "G": 50, "H": 80}.items():
                ws.column_dimensions[col].width = width
            ws.freeze_panes = "A2"
    print(f"\n{len(discrepancias)} discrepancias · reporte: {out}")


if __name__ == "__main__":
    main()
