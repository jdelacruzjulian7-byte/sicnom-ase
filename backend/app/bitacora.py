"""ART-10: bitácora de operaciones del personal de la ASE."""
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import Bitacora, Usuario

log = logging.getLogger(__name__)


def ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def registrar(db: Session, usuario: Usuario | None, accion: str, modulo: str, detalle: str = "",
              resultado: str = "ok", ip: str | None = None, email: str | None = None, commit: bool = True) -> None:
    """Agrega un renglón a la bitácora. Una falla al registrar nunca debe romper la operación principal."""
    try:
        db.add(Bitacora(usuario_id=usuario.id if usuario else None,
                        usuario_email=(usuario.email if usuario else email),
                        accion=accion[:120], modulo=modulo[:30], detalle=(detalle or "")[:500] or None,
                        resultado=resultado, ip=(ip or "")[:45] or None, creado_en=ahora()))
        if commit:
            db.commit()
    except Exception:  # pragma: no cover
        log.exception("No se pudo escribir en la bitácora")
        db.rollback()
