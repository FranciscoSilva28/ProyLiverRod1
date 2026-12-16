"""Orquestación del procesamiento asíncrono (ThreadPoolExecutor) y progreso del job.

El progreso vive en memoria del proceso: válido para desarrollo local y para Cloud Run con
una sola instancia. Con varias instancias habrá que persistirlo en Cloud Storage.
"""

import json
import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from flask import Flask
from google.genai import errors as genai_errors

from app.core.constants import (
    COL_INCIDENT,
    COL_RESOLUCION,
    COLS_CATEGORIZATION,
    COLS_CLOSURE_PRODUCT,
    COLS_RESOLUTION,
)
from app.core.schemas import EvaluacionTicket
from app.services import evaluator, storage
from app.services.cleaning import clean
from app.services.excel_reader import InvalidInputFile, read_tickets
from app.services.scoring import (
    DIMENSIONES,
    apply_ai_results,
    compute_totals,
    requiere_ia,
    score_tiers,
)

log = logging.getLogger(__name__)

CODIGOS_TRANSITORIOS = {429, 500, 502, 503, 504}
MAX_ESPERAS = 7

_progress: dict[str, dict] = {}
_lock = threading.Lock()


def _set(session_id: str, **fields) -> None:
    with _lock:
        _progress.setdefault(session_id, {}).update(fields)


def get_progress(session_id: str) -> dict | None:
    with _lock:
        p = _progress.get(session_id)
        return dict(p) if p else None


def start_analysis(app: Flask, session_id: str, source_path: Path, archivo: str = "") -> None:
    _set(session_id, estado="leyendo", mensaje="Leyendo archivo…")
    threading.Thread(target=_run, args=(app, session_id, source_path, archivo), daemon=True).start()


def _ticket_payload(row: pd.Series) -> dict:
    ctx = lambda cols: [None if pd.isna(row[c]) else row[c] for c in cols]  # noqa: E731
    return {
        "incident_number": row[COL_INCIDENT],
        "resolucion": row[COL_RESOLUCION],
        "categorizacion": ctx(COLS_CATEGORIZATION),
        "resolucion_tiers": ctx(COLS_RESOLUTION),
        "producto_cierre": ctx(COLS_CLOSURE_PRODUCT),
    }


def _es_transitorio(e: Exception) -> bool:
    """Cuota (429) o servicio saturado/caído (5xx): el lote está bien, solo hay que esperar."""
    return isinstance(e, genai_errors.APIError) and e.code in CODIGOS_TRANSITORIOS


def _evaluate_with_retries(batch: list[dict], fn, max_retries: int, sleep=time.sleep) -> list[EvaluacionTicket]:
    """Evalúa un lote y reintenta solo los tickets que falten.

    - Cuota o saturación (429, 5xx): hasta MAX_ESPERAS esperas de 5, 10, 20, 40 y 60 s (~4 min en total);
      no consumen `max_retries`.
    - Respuesta vacía o cortada: repetir el mismo lote daría lo mismo (temperatura 0), así que se divide a la mitad.
    - Otro error: espera 2, 4, 8… s (máx. 30) hasta agotar `max_retries`.
    """
    pending = {t["incident_number"]: t for t in batch}
    results: list[EvaluacionTicket] = []
    intento = esperas = 0
    while pending and intento < max_retries:
        try:
            lote = fn(list(pending.values()))
        except Exception as e:
            if _es_transitorio(e):
                if esperas >= MAX_ESPERAS:
                    log.error("Lote de %s tickets sin evaluar: el modelo sigue sin responder (%s %s)",
                              len(pending), e.code, e.status)
                    break
                espera = min(5 * 2 ** esperas, 60)
                esperas += 1
                log.warning("Modelo saturado o sin cuota (%s %s): espera %s/%s de %ss",
                            e.code, e.status, esperas, MAX_ESPERAS, espera)
                sleep(espera + random.uniform(0, espera / 5))  # que los workers no reintenten a la vez
                continue
            if isinstance(e, evaluator.EmptyModelResponse) and len(pending) > 1:
                tickets = list(pending.values())
                mitad = len(tickets) // 2
                log.warning("Respuesta inválida para %s tickets: se divide el lote (%s)", len(tickets), str(e)[:200])
                for parte in (tickets[:mitad], tickets[mitad:]):
                    results += _evaluate_with_retries(parte, fn, max_retries, sleep)
                return results
            intento += 1
            log.exception("Fallo de lote (intento %s/%s)", intento, max_retries)
            if intento < max_retries:
                sleep(min(2 ** intento, 30))
            continue
        intento += 1
        for r in lote.resultados:
            if r.incident_number in pending:
                results.append(r)
                del pending[r.incident_number]
    return results  # los faltantes los detecta scoring.apply_ai_results


def _evaluar_lotes(tickets: list[dict], fn, cfg) -> list[EvaluacionTicket]:
    """Reparte los tickets en lotes de BATCH_SIZE entre MAX_WORKERS hilos."""
    n = cfg["BATCH_SIZE"]
    with ThreadPoolExecutor(max_workers=cfg["MAX_WORKERS"]) as pool:
        lotes = pool.map(lambda i: _evaluate_with_retries(tickets[i:i + n], fn, cfg["MAX_RETRIES"]),
                         range(0, len(tickets), n))
        return [r for lote in lotes for r in lote]


def _run(app: Flask, session_id: str, source_path: Path, archivo: str = "") -> None:
    """Análisis principal: solo Python, nunca llama a la IA."""
    with app.app_context():
        cfg = app.config
        try:
            df = read_tickets(source_path)
            _set(session_id, estado="calculando", mensaje=f"Calculando puntajes de {len(df):,} tickets…")
            df = score_tiers(clean(df))
            to_eval = df.loc[requiere_ia(df), COL_INCIDENT].tolist()
            sin_ia = [evaluator.placeholder(i, evaluator.JUSTIFICACION_SIN_IA) for i in to_eval]
            df = apply_ai_results(df, sin_ia)
            df = compute_totals(df)
            storage.save_dataframe(session_id, df)
            # El estático queda listo de inmediato; el agente sigue en segundo plano en su pestaña
            if evaluator.backend_agente(cfg) and 0 < len(to_eval) <= cfg["AGENTE_MAX_TICKETS"]:
                start_agente(app, session_id, archivo)
            _set(session_id, estado="completo", mensaje="Análisis completo")
        except InvalidInputFile as e:
            _set(session_id, estado="error", mensaje=str(e))
        except Exception:
            log.exception("Fallo del análisis %s", session_id)
            _set(session_id, estado="error", mensaje="Ocurrió un error al procesar el archivo.")


# --- Pestaña "Análisis con agente" ---------------------------------------------------
# Arranca sola al terminar el análisis principal (o con "Evaluar de nuevo"). Evalúa con IA y deja el
# resultado en otro archivo: las vistas Cerrados / No cerrados, el Excel y el PDF siguen usando el análisis principal.

def _clave_agente(session_id: str) -> str:
    return f"{session_id}:agente"


def get_progress_agente(session_id: str) -> dict | None:
    return get_progress(_clave_agente(session_id))


def start_agente(app: Flask, session_id: str, archivo: str = "") -> bool:
    """Arranca la evaluación con IA. False si ya hay una en curso para esta sesión."""
    clave = _clave_agente(session_id)
    with _lock:  # revisar y marcar en un solo paso: un doble clic no debe llamar dos veces al modelo
        if _progress.get(clave, {}).get("estado") == "evaluando":
            return False
        _progress[clave] = {"estado": "evaluando", "mensaje": ""}
    threading.Thread(target=_run_agente, args=(app, session_id, archivo), daemon=True).start()
    return True


def _guardar_respuestas(cfg, session_id: str, archivo: str, enviados: int, lotes: list) -> None:
    """JSON original de cada llamada, con tokens y tiempos. Si falla, el análisis sigue siendo válido."""
    def respuesta(lote):
        try:
            return json.loads(lote.meta["respuesta_cruda"])
        except (KeyError, TypeError, ValueError):
            return {"resultados": [r.model_dump() for r in lote.resultados]}
    llamadas = [{**{k: v for k, v in lote.meta.items() if k not in ("respuesta_cruda", "modelo")},
                 "respuesta": respuesta(lote)} for lote in lotes]
    try:
        storage.save_respuesta_ia(archivo or "archivo", evaluator.modelo_agente(cfg),
                                  {"session_id": session_id, "tickets_enviados": enviados, "llamadas": llamadas})
    except OSError:
        log.exception("No se pudo guardar la respuesta del agente")


def _run_agente(app: Flask, session_id: str, archivo: str = "") -> None:
    clave = _clave_agente(session_id)
    with app.app_context():
        cfg = app.config
        try:
            df = storage.load_dataframe(session_id)
            df = score_tiers(df[df["evaluable"]].reset_index(drop=True))
            df["score_estatico"] = sum(df[f"pts_{d.nombre}_tiers"] for d in DIMENSIONES)

            lote = [_ticket_payload(r) for _, r in df[requiere_ia(df)].iterrows()]
            fn, respuestas = evaluator.batch_fn(cfg), []

            def evaluar(tickets):
                respuesta = fn(tickets)
                respuestas.append(respuesta)
                return respuesta

            resultados = _evaluar_lotes(lote, evaluar, cfg)
            if respuestas:
                _guardar_respuestas(cfg, session_id, archivo, len(lote), respuestas)
            if not resultados:
                _set(clave, estado="error", mensaje="El modelo no respondió. Espera unos minutos e inténtalo de nuevo.")
                return
            evaluados = {r.incident_number for r in resultados}
            faltan = [t["incident_number"] for t in lote if t["incident_number"] not in evaluados]
            resultados += [evaluator.placeholder(i, evaluator.JUSTIFICACION_ERROR_IA) for i in faltan]

            df = compute_totals(apply_ai_results(df, resultados))
            df["evaluado_ia"] = requiere_ia(df) & ~df[COL_INCIDENT].isin(faltan)
            storage.save_dataframe(session_id, df, storage.PARQUET_AGENTE)
            _set(clave, estado="completo",
                 mensaje=f"{len(faltan)} tickets no se pudieron evaluar. Inténtalo de nuevo." if faltan else "")
        except Exception:
            log.exception("Fallo del análisis con agente %s", session_id)
            _set(clave, estado="error", mensaje="Ocurrió un error al evaluar con el agente.")
