"""Creación de usuarios desde Configuración; solo administradores vigentes."""
import hmac
from dataclasses import asdict

from flask import abort, jsonify, render_template, request, session

from users_auth import UsersUnavailable, UserAlreadyExists, UserOperationError, normalize_role
from users_sessions import revision


def register_users_admin(app):
    def is_current_admin():
        if session.get("hp_role") != "administrador":
            return False
        email = session.get("hp_user", "")
        record = app.extensions["hp_users_source"].command("usuarios_buscar", correo=email).get("usuario")
        return isinstance(record, dict) and str(record.get("correo", "")).strip().casefold() == email.casefold() and normalize_role(record.get("rol", "")) == "administrador"

    @app.get("/usuarios")
    def users_admin():
        try:
            if not is_current_admin():
                abort(403)
        except UsersUnavailable:
            return "No se pudo verificar tu acceso de administrador. Intenta nuevamente.", 503
        return render_template("users.html")

    @app.post("/api/usuarios")
    def create_user():
        if session.get("hp_role") != "administrador":
            return jsonify(error="Solo un administrador puede crear usuarios."), 403
        csrf = request.headers.get("X-CSRF-Token", "")
        expected = session.get("hp_csrf", "")
        if not expected or not hmac.compare_digest(csrf.encode(), expected.encode()):
            return jsonify(error="La sesión del formulario venció. Recarga e intenta nuevamente."), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="El formulario no tiene un formato válido."), 400
        try:
            if not is_current_admin():
                return jsonify(error="Tu cuenta ya no tiene acceso de administrador."), 403
            if not all(isinstance(data.get(key), str) for key in ("nombre", "correo", "password", "rol")):
                return jsonify(error="Completa todos los campos."), 400
            user = app.extensions["hp_users_source"].create(data["nombre"], data["correo"], data["password"], data["rol"])
            return jsonify(usuario=asdict(user), mensaje="Usuario guardado en Usuarios."), 201
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except UserAlreadyExists as error:
            return jsonify(error=str(error)), 409
        except UsersUnavailable as error:
            return jsonify(error=str(error)), 503

    @app.route("/api/usuarios", methods=["GET", "PATCH", "DELETE"])
    def manage_users():
        if session.get("hp_role") != "administrador":
            return jsonify(error="Solo un administrador puede gestionar usuarios."), 403
        if request.method != "GET":
            csrf, expected = request.headers.get("X-CSRF-Token", ""), session.get("hp_csrf", "")
            if not expected or not hmac.compare_digest(csrf.encode(), expected.encode()):
                return jsonify(error="La sesión del formulario venció. Recarga la página."), 403
        try:
            if not is_current_admin():
                return jsonify(error="Tu cuenta ya no tiene acceso de administrador."), 403
            source = app.extensions["hp_users_source"]
            if request.method == "GET":
                response = jsonify(usuarios=[asdict(user) for user in source.list_users()], actual=session["hp_user"])
                response.headers["Cache-Control"] = "no-store"
                return response
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or not isinstance(data.get("correo_original"), str):
                return jsonify(error="Selecciona un usuario válido."), 400
            original = data["correo_original"].strip().casefold()
            if not original or len(original)>254:
                return jsonify(error="Selecciona un usuario válido."), 400
            actor = session["hp_user"]
            if request.method == "DELETE":
                if original == actor.casefold():
                    return jsonify(error="No puedes eliminar tu propia cuenta."), 409
                revision(original, revoke=True)
                source.delete(original, actor)
                revision(original, revoke=True)
                return jsonify(mensaje="Usuario eliminado.")
            if not all(isinstance(data.get(key), str) for key in ("nombre", "correo", "rol")):
                return jsonify(error="Completa nombre, correo y rol."), 400
            # Revocar antes del cambio impide mantener accesos con roles antiguos.
            revision(original, revoke=True)
            revision(data["correo"].strip().casefold(), revoke=True)
            user = source.update(original, data["nombre"], data["correo"], data["rol"], actor)
            revision(original, revoke=True)
            revision(user.email, revoke=True)
            own = original == actor.casefold()
            if own:
                session.clear()
            return jsonify(usuario=asdict(user), mensaje="Usuario actualizado.", iniciar_sesion=own)
        except (ValueError, UserAlreadyExists) as error:
            return jsonify(error=str(error)), 409 if isinstance(error, UserAlreadyExists) else 400
        except UserOperationError as error:
            return jsonify(error=str(error)), error.status
        except UsersUnavailable as error:
            return jsonify(error=str(error)), 503

    @app.put("/api/usuarios/password")
    def change_user_password():
        if session.get("hp_role") != "administrador":
            return jsonify(error="Solo un administrador puede cambiar contraseñas."), 403
        csrf, expected = request.headers.get("X-CSRF-Token", ""), session.get("hp_csrf", "")
        if not expected or not hmac.compare_digest(csrf.encode(), expected.encode()):
            return jsonify(error="La sesión del formulario venció. Recarga la página."), 403
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in ("correo_original", "password", "confirmPassword")):
            return jsonify(error="Completa la nueva contraseña y su confirmación."), 400
        email = data["correo_original"].strip().casefold()
        if not email or len(email)>254 or not 8 <= len(data["password"]) <= 1024:
            return jsonify(error="Selecciona un usuario y escribe una contraseña de 8 a 1024 caracteres."), 400
        if data["password"] != data["confirmPassword"]:
            return jsonify(error="Las contraseñas no coinciden."), 400
        try:
            if not is_current_admin():
                return jsonify(error="Tu cuenta ya no tiene acceso de administrador."), 403
            revision(email, revoke=True)
            app.extensions["hp_users_source"].change_password(email, data["password"], session["hp_user"])
            revision(email, revoke=True)
            own = email == session["hp_user"].casefold()
            if own:
                session.clear()
            return jsonify(mensaje="Contraseña actualizada. Las sesiones anteriores se cerraron.", iniciar_sesion=own)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except UserOperationError as error:
            return jsonify(error=str(error)), error.status
        except UsersUnavailable as error:
            return jsonify(error=str(error)), 503
