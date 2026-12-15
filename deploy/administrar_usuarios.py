"""Administrar Usuarios sin escribir contraseñas en texto en Google Sheets."""
import argparse
import getpass
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv, set_key
from werkzeug.security import generate_password_hash
from users_auth import ROLES, SheetsUsers, UsersUnavailable


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preparar")
    save = commands.add_parser("guardar")
    save.add_argument("--nombre", required=True)
    save.add_argument("--correo", required=True)
    save.add_argument("--rol", required=True, choices=sorted(ROLES))
    bootstrap = commands.add_parser("importar-acceso-actual")
    bootstrap.add_argument("--nombre", required=True)
    activate = commands.add_parser("activar")
    activate.add_argument("--correo", required=True)
    args = parser.parse_args()
    source = SheetsUsers()
    if args.command == "preparar":
        source.command("usuarios_preparar")
        print("Tabla Usuarios preparada con Nombre, Correo, Contraseña y Rol.")
        return
    if args.command == "activar":
        user = source.authenticate(args.correo, getpass.getpass("Contraseña del administrador: "))
        if not user or user.role != "administrador":
            raise UsersUnavailable("No se activa: falta verificar un administrador válido desde Usuarios.")
        set_key(str(ROOT / ".env"), "HP_AUTH_SOURCE", "sheets")
        print("Conexión verificada. Reinicia HTTP y HTTPS para activar el login desde Usuarios.")
        return
    if args.command == "guardar":
        password = getpass.getpass("Contraseña (no se muestra): ")
        if len(password) < 12:
            raise UsersUnavailable("Usa una contraseña de al menos 12 caracteres.")
        if password != getpass.getpass("Repite la contraseña: "):
            raise UsersUnavailable("Las contraseñas no coinciden.")
        email, role = args.correo, args.rol
        password_hash = generate_password_hash(password, method="pbkdf2:sha256:1000000")
    else:
        email = os.getenv("HP_LOGIN_USER", "")
        password_hash = os.getenv("HP_LOGIN_PASSWORD_HASH", "")
        role = "administrador"
        if not email or not password_hash:
            raise UsersUnavailable("No existe un acceso actual para importar.")
    source.command("usuarios_guardar", nombre=args.nombre, correo=email, rol=role, contrasena_hash=password_hash)
    print("Usuario guardado. La contraseña original no se envió ni se almacenó en la hoja.")


if __name__ == "__main__":
    try:
        main()
    except UsersUnavailable as error:
        raise SystemExit(str(error)) from None
