"""Sobe o Controle TI em http://127.0.0.1:5055 com o banco de demonstração."""
import sys
from pathlib import Path
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1]))
from controle_ti import create_app  # noqa: E402

app = create_app(str(AQUI / "dados"))
app.config["SESSION_COOKIE_SECURE"] = False
app.run(host="127.0.0.1", port=5055, debug=False, use_reloader=False)
