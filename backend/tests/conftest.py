import os
import tempfile

# Las pruebas usan SQLite en un archivo temporal (no necesitan PostgreSQL, Redis ni Docker).
_dir = tempfile.mkdtemp()
# TEST_DATABASE_URL permite correr las mismas pruebas contra PostgreSQL real.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_dir}/test.db"
os.environ["ADMIN_EMAIL"] = "admin@prueba.mx"
os.environ["ADMIN_PASSWORD"] = "ClaveSegura123"
os.environ["SECRET_KEY"] = "clave-de-pruebas"
