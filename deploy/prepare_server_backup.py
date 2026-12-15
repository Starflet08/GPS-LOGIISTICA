"""Crea una copia privada y consistente para migrar el servidor (no subir a Git)."""
import ast
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[1]


def prepare():
    source = ROOT / ".env"
    if not source.is_file():
        raise SystemExit("Falta .env en el proyecto original.")
    destination = ROOT / "data" / "server-transfer" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    destination.mkdir(parents=True, exist_ok=False)
    os.chmod(destination, 0o700)
    values = dotenv_values(source)
    if not values.get("CONTROL_VEHICULAR_API_URL"):
        module = ast.parse((ROOT / "control_vehicular.py").read_text(encoding="utf-8-sig"))
        for node in module.body:
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "DEFAULT_URL" for target in node.targets):
                values["CONTROL_VEHICULAR_API_URL"] = ast.literal_eval(node.value)
    if not values.get("CONTROL_VEHICULAR_API_URL") or not values.get("HP_SESSION_SECRET"):
        raise SystemExit("Falta la URL privada de Google o la clave de sesión.")
    values["HP_COOKIE_SECURE"] = "1"
    values["HP_SESSION_COOKIE_NAME"] = "hp_logistica_session"
    private_env = destination / ".env"
    private_env.touch(mode=0o600)
    for key, value in values.items():
        if value is not None:
            set_key(str(private_env), key, value)
    db_directory = destination / "data"
    db_directory.mkdir(mode=0o700)
    for name in ["flotas.sqlite3", "role_permissions.sqlite3", "users_sessions.sqlite3"]:
        db_path = ROOT / "data" / name
        if not db_path.exists():
            continue
        with closing(sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)) as origin, closing(sqlite3.connect(db_directory / name)) as target:
            origin.backup(target)
        os.chmod(db_directory / name, 0o600)
    print("Copia privada preparada en:", destination)
    print("Contiene credenciales y bases locales. Transfiérela solo al servidor autorizado; nunca a GitHub.")


if __name__ == "__main__":
    prepare()
