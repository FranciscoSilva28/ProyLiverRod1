"""Orquestación del procesamiento asíncrono (ThreadPoolExecutor) y progreso del job."""


def start_analysis(session_id: str, source_path: str) -> None:
    """Lee → limpia → scoring Python → Gemini por lotes → totales → guarda .parquet."""
    raise NotImplementedError


def get_progress(session_id: str) -> dict:
    """Devuelve {'procesados': int, 'total': int, 'estado': str}."""
    raise NotImplementedError
