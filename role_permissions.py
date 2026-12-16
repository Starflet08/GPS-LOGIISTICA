"""Permisos por módulo compartidos por HTTP y HTTPS, sin caché de acceso."""
import hmac
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import abort, jsonify, redirect, render_template, request, session
from users_auth import ROLES, normalize_role, UsersUnavailable

MODULES = {"gps": "Monitoreo GPS (panel, mapa y recorridos)", "control": "Control vehicular (tablero y reportes)",
           "flotas": "Flotas por base", "usuarios": "Usuarios y contraseñas", "permisos": "Permisos por rol"}
ADMIN_ONLY = {"usuarios", "permisos"}


def register_role_permissions(app):
    app.config.setdefault("ROLE_PERMISSIONS_DB", str(Path(app.root_path) / "data" / "role_permissions.sqlite3"))

    @contextmanager
    def connect():
        db = sqlite3.connect(app.config["ROLE_PERMISSIONS_DB"], timeout=5)
        try:
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS permissions (role TEXT, module TEXT, allowed INTEGER NOT NULL, PRIMARY KEY(role,module))")
                yield db
        finally:
            db.close()

    def matrix():
        result = {role: {module: role == "administrador" or module not in ADMIN_ONLY for module in MODULES} for role in ROLES}
        with connect() as db:
            for role, module, allowed in db.execute("SELECT role,module,allowed FROM permissions"):
                if role in ROLES and module in MODULES and role != "administrador" and module not in ADMIN_ONLY:
                    result[role][module] = bool(allowed)
        return result

    def allowed(module):
        role = normalize_role(session.get("hp_role", ""))
        return matrix().get(role, {}).get(module, False)

    def start_url():
        return next((url for module, url in [("gps", "/"), ("control", "/control-vehicular"), ("flotas", "/flotas"), ("usuarios", "/usuarios"), ("permisos", "/permisos")] if allowed(module)), "/sin-modulos")

    app.extensions["role_permissions"] = {"allowed": allowed, "matrix": matrix}
    app.context_processor(lambda: {"can_use": allowed, "app_start_url": start_url()})

    @app.before_request
    def require_module():
        if not session.get("hp_user") or request.endpoint in {"static", "hp_login", "hp_logout", "pwa_manifest", "pwa_worker"}:
            return
        path = request.path
        if path == "/" and not allowed("gps"):
            return redirect(start_url())
        module = None
        if path.startswith(("/api/usuarios", "/usuarios")):
            module = "usuarios"
        elif path.startswith(("/api/permisos", "/permisos")):
            module = "permisos"
        elif path.startswith(("/control-vehicular", "/api/control-vehicular")):
            module = "control"
        elif path == "/api/combustible" or path.startswith("/api/documentos-vehiculos"):
            if allowed("gps") or allowed("control"):
                return
            module = "gps"
        elif path.startswith("/api/flotas"):
            # El filtro de flota de GPS necesita la lista, sin habilitar su administración.
            if path == "/api/flotas" and request.method == "GET" and allowed("gps"):
                return
            module = "flotas"
        elif path == "/flotas":
            module = "flotas"
        elif path.startswith("/api/"):
            module = "gps"
        if module and not allowed(module):
            if path.startswith("/api/"):
                return jsonify(error="Tu rol no tiene acceso a este módulo."), 403
            return render_template("no_modules.html", forbidden=True), 403

    @app.get("/sin-modulos")
    def no_modules():
        if start_url() != "/sin-modulos":
            return redirect(start_url())
        return render_template("no_modules.html", forbidden=False)

    @app.get("/flotas")
    def fleets_page():
        return render_template("fleets.html", fleet_standalone=True)

    def current_admin():
        if session.get("hp_role") != "administrador":
            return False
        record = app.extensions["hp_users_source"].command("usuarios_buscar", correo=session["hp_user"]).get("usuario")
        return isinstance(record, dict) and str(record.get("correo", "")).casefold() == session["hp_user"].casefold() and normalize_role(record.get("rol", "")) == "administrador"

    @app.get("/permisos")
    def permissions_page():
        try:
            if not current_admin():
                abort(403)
        except UsersUnavailable:
            return "No se pudo verificar tu acceso. Intenta nuevamente.", 503
        return render_template("permissions.html", modules=MODULES, permissions=matrix(), roles=[("administrador", "Administrador"), ("logistica", "Logística"), ("direccion", "Dirección"), ("empleado", "Empleado")])

    @app.route("/api/permisos", methods=["GET", "PUT"])
    def permissions_api():
        if request.method == "PUT":
            expected, csrf = session.get("hp_csrf", ""), request.headers.get("X-CSRF-Token", "")
            if not expected or not hmac.compare_digest(expected.encode(), csrf.encode()):
                return jsonify(error="Recarga la página e intenta nuevamente."), 403
        try:
            if not current_admin():
                return jsonify(error="Solo administradores pueden configurar permisos."), 403
        except UsersUnavailable:
            return jsonify(error="No se pudo verificar tu acceso de administrador."), 503
        if request.method == "PUT":
            data = request.get_json(silent=True)
            values = data.get("permisos") if isinstance(data, dict) else None
            if not isinstance(values, dict) or set(values) != ROLES or any(not isinstance(v, dict) or set(v) != set(MODULES) or any(type(x) is not bool for x in v.values()) for v in values.values()):
                return jsonify(error="Revisa los permisos de los cuatro roles."), 400
            if not all(values["administrador"].values()) or any(values[r][m] for r in ROLES - {"administrador"} for m in ADMIN_ONLY):
                return jsonify(error="Usuarios y Permisos son exclusivos de administradores; el administrador conserva todos los módulos."), 400
            with connect() as db:
                db.executemany("INSERT INTO permissions VALUES (?,?,?) ON CONFLICT(role,module) DO UPDATE SET allowed=excluded.allowed", [(r, m, int(values[r][m])) for r in ROLES for m in MODULES])
        response = jsonify(permisos=matrix(), mensaje="Permisos guardados. Se aplican al siguiente acceso a cada módulo.")
        response.headers["Cache-Control"] = "no-store"
        return response
