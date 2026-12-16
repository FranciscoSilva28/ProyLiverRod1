from types import SimpleNamespace

import pandas as pd
import pytest

from app import create_app
from app.config import Config
from app.core.constants import COLS_TO_READ
from app.core.schemas import EvaluacionTicket
from app.services import storage
from app.services.cleaning import clean
from app.services.scoring import apply_ai_results, compute_totals, score_tiers


@pytest.fixture
def app(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SECRET_KEY = "test"
        GCP_PROJECT = "proyecto-prueba"
        GEMINI_ENABLED = True
        GCS_BUCKET = ""
        LOCAL_SESSIONS_DIR = str(tmp_path / "sessions")
        RESPUESTAS_IA_DIR = str(tmp_path / "respuestas_ia")
        GEMINI_MODEL = "modelo-prueba"
        # Aislar de tu .env local (EVALUATOR_BACKEND=stub, lotes chicos para Ollama, API key, etc.)
        GEMINI_API_KEY = ""
        EVALUATOR_BACKEND = ""
        AGENTE_MAX_TICKETS, CHAT_ENABLED = 5, True
        BATCH_SIZE, MAX_WORKERS, MAX_RETRIES = 50, 10, 3

    storage._cache.clear()
    app = create_app(TestConfig)
    with app.app_context():
        yield app
    storage._cache.clear()


def ev(incident, disp=True, sint=True, sol=True, txt="ok") -> EvaluacionTicket:
    return EvaluacionTicket(
        incident_number=incident, dispositivo_en_aw=disp, sintoma_cumple=sint, solucion_cumple=sol,
        justificacion_dispositivo=txt, justificacion_sintoma=txt, justificacion_solucion=txt,
    )


def scored_df(rows: list[dict], evaluaciones: dict[str, EvaluacionTicket] | None = None) -> pd.DataFrame:
    """DataFrame final (como el .parquet) a partir de filas mínimas."""
    base = {c: "X" for c in COLS_TO_READ}
    base["Status"] = "Cerrado"
    base["LastResolvedDate"] = None
    df = score_tiers(clean(pd.DataFrame([{**base, **r} for r in rows])))
    evaluaciones = evaluaciones or {}
    res = [evaluaciones.get(i, ev(i, False, False, False)) for i in df.loc[df["aw_valido"], "IncidentNumber"]]
    return compute_totals(apply_ai_results(df, res))


class FakeModels:
    """Sustituto de client.models: devuelve respuestas guionadas y registra las llamadas."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=list(contents) if isinstance(contents, list) else contents, config=config))
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeClient:
    def __init__(self, responses):
        self.models = FakeModels(responses)
