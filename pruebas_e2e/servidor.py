"""Backend de pruebas para las pruebas de interfaz: base SQLite temporal y modo demostración del SAT (SAT_SIMULADO=true).
Uso:  python pruebas_e2e/servidor.py      (deja el servidor en http://127.0.0.1:8000)"""
import os
import sys
import tempfile

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
d = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite:///{d}/e2e.db", ADMIN_EMAIL="admin@e2e.mx", ADMIN_PASSWORD="ClaveSegura123",
                  SECRET_KEY="clave-e2e-" + "x" * 30, REPORTES_DIR=f"{d}/reportes", REDIS_URL="redis://127.0.0.1:1/0", CORS_ORIGINS="*", SAT_SIMULADO="true")
sys.path.insert(0, RAIZ)

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
