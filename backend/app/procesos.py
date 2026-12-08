"""Orquestación: lo que se ejecuta después de cargar y validar comprobantes."""
from sqlalchemy.orm import Session

from .alertas import generar_alertas
from .cruces import ejecutar_cruces
from .padrones import reconstruir_padron, reconstruir_todos
from .riesgo import analizar


def actualizar_todo(db: Session, municipio_id: int | None = None) -> dict:
    """Padrones -> cruces de RFC -> análisis de riesgo -> alertas. Los cruces y las alertas siempre son globales."""
    padron = reconstruir_padron(db, municipio_id) if municipio_id else reconstruir_todos(db)
    cruces = ejecutar_cruces(db)
    riesgo = analizar(db, municipio_id)
    alertas = generar_alertas(db)
    return {"padron": padron, "cruces": cruces, "riesgo": riesgo, "alertas": alertas}
