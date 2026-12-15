"""HTTPS local para pruebas de instalación de la PWA en teléfonos."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HP_COOKIE_SECURE"] = "1"

from app import app

if __name__ == "__main__":
    certificate = ROOT / "data" / "https" / "server.crt"
    private_key = ROOT / "data" / "https" / "server.key"
    if not certificate.exists() or not private_key.exists():
        raise SystemExit("Ejecuta primero deploy/configurar_https.ps1.")
    app.run(host="0.0.0.0", port=5443, debug=False,
            ssl_context=(str(certificate), str(private_key)))
