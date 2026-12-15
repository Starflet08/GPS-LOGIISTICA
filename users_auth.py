"""Autenticación privada contra la pestaña Usuarios de Google Sheets."""
import os
import re
import unicodedata
from dataclasses import dataclass

import requests
from werkzeug.security import check_password_hash, generate_password_hash
from control_vehicular import DEFAULT_URL


ROLES = {"administrador", "logistica", "direccion", "empleado"}


class UsersUnavailable(Exception):
    pass


class UserAlreadyExists(Exception):
    pass


class UserOperationError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


def normalize_role(value):
    value = unicodedata.normalize("NFKD", str(value).strip().casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


@dataclass(frozen=True)
class User:
    name: str
    email: str
    role: str


class SheetsUsers:
    def command(self, action, **values):
        url = os.getenv("HP_USERS_API_URL", "").strip() or os.getenv("CONTROL_VEHICULAR_API_URL", "").strip() or DEFAULT_URL
        token = os.getenv("HP_USERS_API_TOKEN", "").strip() or os.getenv("CONTROL_VEHICULAR_API_TOKEN", "").strip()
        if not url.startswith("https://script.google.com/macros/s/") or not token:
            raise UsersUnavailable("Falta configurar la conexión privada con Usuarios.")
        try:
            response = requests.post(url, json={"accion": action, "token": token, **values}, timeout=(4, 20))
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            raise UsersUnavailable("No se pudo consultar Usuarios. Intenta nuevamente en un momento.") from error
        if isinstance(data, dict) and data.get("codigo") == "correo_duplicado":
            raise UserAlreadyExists("Ya existe un usuario con ese correo.")
        errors = {
            "usuario_no_encontrado": ("El usuario ya no existe. Actualiza la lista.", 404),
            "ultimo_administrador": ("Debe quedar al menos un administrador.", 409),
            "cuenta_actual": ("No puedes eliminar la cuenta con la que estás conectado.", 409),
            "sin_permiso": ("Tu cuenta ya no tiene permisos de administrador.", 403),
            "datos_invalidos": ("Revisa el nombre, correo y rol.", 400),
        }
        if isinstance(data, dict) and data.get("codigo") in errors:
            raise UserOperationError(*errors[data["codigo"]])
        if not isinstance(data, dict) or data.get("error"):
            raise UsersUnavailable("Revisa la implementación privada y la tabla Usuarios de Google.")
        return data

    def create(self, name, email, password, role):
        name, email, role = str(name).strip(), str(email).strip().casefold(), normalize_role(role)
        if not name or len(name) > 100 or name.startswith("="):
            raise ValueError("Escribe un nombre válido de hasta 100 caracteres.")
        if len(email) > 254 or not re.fullmatch(r"[^\s@=]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Escribe un correo electrónico válido.")
        if role not in ROLES:
            raise ValueError("Selecciona uno de los cuatro roles disponibles.")
        if not isinstance(password, str) or not 8 <= len(password) <= 1024:
            raise ValueError("La contraseña debe tener entre 8 y 1024 caracteres.")
        if self.command("usuarios_buscar", correo=email).get("usuario") is not None:
            raise UserAlreadyExists("Ya existe un usuario con ese correo.")
        password_hash = generate_password_hash(password, method="pbkdf2:sha256:1000000")
        data = self.command("usuarios_guardar", nombre=name, correo=email, rol=role,
                            contrasena_hash=password_hash, crear_solo=True)
        if data.get("ok") is not True:
            raise UsersUnavailable("No se pudo confirmar el guardado del usuario.")
        return User(name, email, role)

    def list_users(self):
        records = self.command("usuarios_listar").get("usuarios")
        if not isinstance(records, list):
            raise UsersUnavailable("No se pudo obtener la lista de usuarios.")
        return [User(str(r.get("nombre", "")), str(r.get("correo", "")), normalize_role(r.get("rol", ""))) for r in records]

    def update(self, original, name, email, role, actor):
        name, email, role = name.strip(), email.strip().casefold(), normalize_role(role)
        if not name or len(name)>100 or name.startswith("=") or len(email)>254 or not re.fullmatch(r"[^\s@=]+@[^\s@]+\.[^\s@]+", email) or role not in ROLES:
            raise ValueError("Revisa el nombre, correo y rol.")
        result = self.command("usuarios_editar", correo_original=original, nombre=name, correo=email, rol=role, actor=actor)
        if result.get("ok") is not True:
            raise UsersUnavailable("No se pudo confirmar el cambio.")
        return User(name, email, role)

    def delete(self, email, actor):
        if self.command("usuarios_eliminar", correo_original=email, actor=actor).get("ok") is not True:
            raise UsersUnavailable("No se pudo confirmar la eliminación.")

    def change_password(self, email, password, actor):
        if not isinstance(password, str) or not 8 <= len(password) <= 1024:
            raise ValueError("La contraseña debe tener entre 8 y 1024 caracteres.")
        password_hash = generate_password_hash(password, method="pbkdf2:sha256:1000000")
        result = self.command("usuarios_password", correo_original=email,
                              contrasena_hash=password_hash, actor=actor)
        if result.get("ok") is not True:
            raise UsersUnavailable("No se pudo confirmar el cambio de contraseña.")

    def authenticate(self, email, password):
        email = str(email).strip().casefold()
        if not email or "@" not in email or not password or len(email) > 254 or len(password) > 1024:
            return None
        data = self.command("usuarios_buscar", correo=email)
        record = data.get("usuario")
        if record is None:
            return None
        if not isinstance(record, dict):
            raise UsersUnavailable("La tabla Usuarios no tiene el formato esperado.")
        role = normalize_role(record.get("rol", ""))
        name = str(record.get("nombre", "")).strip()
        stored_email = str(record.get("correo", "")).strip().casefold()
        password_hash = record.get("contrasena_hash", "")
        if role not in ROLES or not name or stored_email != email:
            return None
        # Nunca se aceptan contraseñas en texto, MD5 ni SHA-256 simple.
        if not isinstance(password_hash, str) or not password_hash.startswith(("scrypt:", "pbkdf2:sha256:")):
            return None
        try:
            valid = check_password_hash(password_hash, password)
        except (ValueError, TypeError, OverflowError):
            return None
        return User(name, stored_email, role) if valid else None
