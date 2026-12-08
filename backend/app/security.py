"""Contraseñas (scrypt, solo biblioteca estándar) y tokens JWT."""
import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from .config import settings

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    b64 = lambda b: base64.b64encode(b).decode()
    return f"scrypt${_N}${_R}${_P}${b64(salt)}${b64(h)}"


def verify_password(password: str, almacenado: str) -> bool:
    try:
        _, n, r, p, salt, esperado = almacenado.split("$")
        h = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                           n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(h, base64.b64decode(esperado))
    except Exception:
        return False


def crear_token(usuario_id: int, rol: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_horas)
    return jwt.encode({"sub": str(usuario_id), "rol": rol, "exp": exp}, settings.secret_key, algorithm="HS256")


def decodificar_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=["HS256"])
