"""Orquestación del procesamiento asíncrono (ThreadPoolExecutor) y progreso del job.

El progreso vive en memoria del proceso: válido para desarrollo local y para Cloud Run con
una sola instancia. Con varias instancias habrá que persistirlo en Cloud Storage.
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
from flask import Flask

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
from app.services.scoring import MissingEvaluations, apply_ai_results, compute_totals, score_dispositivo_tiers

log = logging.getLogger(__name__)

_progress: dict[str, dict] = {}
_lock = threading.Lock()


def _set(session_id: str, **fields) -> None:
    with _lock:
        _progress.setdefault(session_id, {}).update(fields)


def _add_processed(session_id: str, n: int) -> None:
    with _lock:
        _progress[session_id]["procesados"] += n


def get_progress(session_id: str) -> dict | None:
    with _lock:
        p = _progress.get(session_id)
        return dict(p) if p else None


def start_analysis(app: Flask, session_id: str, source_path: Path) -> None:
    _set(session_id, estado="leyendo", procesados=0, total=0, mensaje="Leyendo archivo…")
    threading.Thread(target=_run, args=(app, session_id, source_path), daemon=True).start()


def _ticket_payload(row: pd.Series) -> dict:
    ctx = lambda cols: [None if pd.isna(row[c]) else row[c] for c in cols]  # noqa: E731
    return {
        "incident_number": row[COL_INCIDENT],
        "resolucion": row[COL_RESOLUCION],
        "categorizacion": ctx(COLS_CATEGORIZATION),
        "resolucion_tiers": ctx(COLS_RESOLUTION),
        "producto_cierre": ctx(COLS_CLOSURE_PRODUCT),
    }


def _evaluate_with_retries(batch: list[dict], fn, max_retries: int, sleep=time.sleep) -> list[EvaluacionTicket]:
    """Evalúa un lote; reintenta solo los tickets que falten o el lote completo si falla.

    Tras un error espera 2, 4, 8… s (máx. 30) para no agravar límites de cuota (429).
    """
    pending = {t["incident_number"]: t for t in batch}
    results: list[EvaluacionTicket] = []
    for attempt in range(1, max_retries + 1):
        try:
            lote = fn(list(pending.values()))
        except Exception:
            log.exception("Fallo de lote (intento %s/%s)", attempt, max_retries)
            if attempt < max_retries:
                sleep(min(2 ** attempt, 30))
            continue
        for r in lote.resultados:
            if r.incident_number in pending:
                results.append(r)
                del pending[r.incident_number]
        if not pending:
            break
    return results  # los faltantes los detecta scoring.apply_ai_results


def _run(app: Flask, session_id: str, source_path: Path) -> None:
    with app.app_context():
        cfg = app.config
        try:
            df = score_dispositivo_tiers(clean(read_tickets(source_path)))

            to_eval = [_ticket_payload(r) for _, r in df[df["aw_valido"]].iterrows()]
            batch_size = cfg["BATCH_SIZE"]
            batches = [to_eval[i:i + batch_size] for i in range(0, len(to_eval), batch_size)]
            modo_ia = cfg["GEMINI_ENABLED"]
            fn = evaluator.evaluate_batch if modo_ia else evaluator.evaluate_batch_stub

            _set(session_id, estado="evaluando", total=len(to_eval), modo_ia=modo_ia,
                 mensaje=f"Evaluando {len(to_eval):,} tickets con AW válido…")

            resultados: list[EvaluacionTicket] = []
            with ThreadPoolExecutor(max_workers=cfg["MAX_WORKERS"]) as pool:
                futures = {pool.submit(_evaluate_with_retries, b, fn, cfg["MAX_RETRIES"]): len(b) for b in batches}
                for fut in as_completed(futures):
                    resultados.extend(fut.result())
                    _add_processed(session_id, futures[fut])

            _set(session_id, estado="generando", mensaje="Generando resultados…")
            try:
                df = apply_ai_results(df, resultados)
                no_evaluados = 0
            except MissingEvaluations as e:
                # No detener 66k tickets por unos cuantos: quedan en 0 con justificación explícita
                log.warning("%s tickets sin evaluación tras reintentos", len(e.incident_numbers))
                resultados += [evaluator.placeholder(i, evaluator.JUSTIFICACION_ERROR_IA) for i in e.incident_numbers]
                df = apply_ai_results(df, resultados)
                no_evaluados = len(e.incident_numbers)
            df = compute_totals(df)
            storage.save_dataframe(session_id, df)
            mensaje = "Análisis completo"
            if no_evaluados:
                mensaje += f" · {no_evaluados:,} tickets no se pudieron evaluar con IA"
            _set(session_id, estado="completo", mensaje=mensaje, no_evaluados=no_evaluados)
        except InvalidInputFile as e:
            _set(session_id, estado="error", mensaje=str(e))
        except Exception:
            log.exception("Fallo del análisis %s", session_id)
            _set(session_id, estado="error", mensaje="Ocurrió un error al procesar el archivo.")
