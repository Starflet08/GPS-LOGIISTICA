"""Flotas locales y asignación exclusiva de vehículos, persistidas en SQLite."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request

@contextmanager
def conexion():
    path = Path(current_app.config["FLEETS_DB"])
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS flotas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL COLLATE NOCASE,
            estado TEXT NOT NULL DEFAULT '',
            UNIQUE(estado,nombre)
        );
        -- Se conserva la columna estado por compatibilidad con bases existentes.
        -- El nombre de la flota ahora es el nombre libre de la base.
        CREATE TRIGGER IF NOT EXISTS base_nombre_insert BEFORE INSERT ON flotas
        WHEN EXISTS(SELECT 1 FROM flotas WHERE nombre=NEW.nombre COLLATE NOCASE)
        BEGIN SELECT RAISE(ABORT, 'base_exists'); END;
        CREATE TRIGGER IF NOT EXISTS base_nombre_update BEFORE UPDATE OF nombre ON flotas
        WHEN EXISTS(SELECT 1 FROM flotas WHERE id<>NEW.id AND nombre=NEW.nombre COLLATE NOCASE)
        BEGIN SELECT RAISE(ABORT, 'base_exists'); END;
        CREATE TABLE IF NOT EXISTS flota_vehiculos (
            imei TEXT PRIMARY KEY,
            flota_id INTEGER NOT NULL REFERENCES flotas(id) ON DELETE CASCADE,
            nombre TEXT NOT NULL
        );
    """)
    try:
        with db:
            yield db
    finally:
        db.close()


def miembros_flota(flota_id):
    with conexion() as db:
        if flota_id == "sin-flota":
            return {row["imei"] for row in db.execute("SELECT imei FROM flota_vehiculos")}
        if not db.execute("SELECT 1 FROM flotas WHERE id=?", (flota_id,)).fetchone():
            raise ValueError("La flota seleccionada ya no existe.")
        return {row["imei"] for row in db.execute("SELECT imei FROM flota_vehiculos WHERE flota_id=?", (flota_id,))}


def register_fleets(app, device_provider):
    app.config.setdefault("FLEETS_DB", str(Path(app.root_path) / "data" / "flotas.sqlite3"))
    bp = Blueprint("flotas", __name__)

    @bp.before_request
    def validar_json():
        if request.method in {"POST", "PATCH"} and not isinstance(request.get_json(silent=True), dict):
            return jsonify(error="Envía los datos de la flota o vehículo como un objeto JSON."), 400

    @bp.get("/api/flotas")
    def listar():
        with conexion() as db:
            rows = db.execute("SELECT id,nombre FROM flotas ORDER BY nombre").fetchall()
            members = db.execute("SELECT * FROM flota_vehiculos ORDER BY nombre").fetchall()
            result = [dict(row, base=row["nombre"], vehiculos=[{"imei": item["imei"], "nombre": item["nombre"]} for item in members if item["flota_id"] == row["id"]]) for row in rows]
        return jsonify(code=0, flotas=result)

    @bp.get("/api/flotas/dispositivos")
    def available_devices():
        devices = device_provider()
        return jsonify(dispositivos=[{"imei": str(d.get("imei", "")), "deviceName": d.get("deviceName") or d.get("vehicleName") or str(d.get("imei", ""))} for d in devices])

    def datos_flota():
        data = request.get_json(silent=True) or {}
        nombre = data.get("base", data.get("nombre", ""))
        if not isinstance(nombre, str):
            raise ValueError("El nombre de la base debe ser un texto.")
        nombre = nombre.strip()
        if not nombre or len(nombre) > 80:
            raise ValueError("Indica un nombre de base de 1 a 80 caracteres.")
        return nombre

    @bp.route("/api/flotas", methods=["POST"])
    @bp.route("/api/flotas/<int:flota_id>", methods=["PATCH"])
    def guardar(flota_id=None):
        try:
            nombre = datos_flota()
            with conexion() as db:
                if flota_id is None:
                    flota_id = db.execute("INSERT INTO flotas(nombre,estado) VALUES(?,?)", (nombre, "")).lastrowid
                elif not db.execute("UPDATE flotas SET nombre=? WHERE id=?", (nombre, flota_id)).rowcount:
                    return jsonify(error="La flota ya no existe."), 404
            return jsonify(code=0, id=flota_id), 201 if request.method == "POST" else 200
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except sqlite3.IntegrityError:
            return jsonify(error="Ya existe una base con ese nombre."), 409

    @bp.delete("/api/flotas/<int:flota_id>")
    def eliminar(flota_id):
        with conexion() as db:
            if not db.execute("DELETE FROM flotas WHERE id=?", (flota_id,)).rowcount:
                return jsonify(error="La flota ya no existe."), 404
        return jsonify(code=0)

    @bp.post("/api/flotas/<int:flota_id>/vehiculos")
    def agregar(flota_id):
        imei = str((request.get_json(silent=True) or {}).get("imei", "")).strip()
        if not imei:
            return jsonify(error="Selecciona un vehículo."), 400
        # Validar contra la cuenta actual, sin crear ni eliminar equipos de Tracksolid.
        try:
            devices = device_provider()
        except Exception:
            return jsonify(error="No se pudo verificar el vehículo en Tracksolid. Intenta de nuevo."), 502
        gps = next((item for item in devices if str(item.get("imei")) == imei), None)
        if gps is None:
            return jsonify(error="Ese vehículo no pertenece a la cuenta de Tracksolid."), 400
        try:
            with conexion() as db:
                if not db.execute("SELECT 1 FROM flotas WHERE id=?", (flota_id,)).fetchone():
                    return jsonify(error="La flota ya no existe."), 404
                db.execute("INSERT INTO flota_vehiculos(imei,flota_id,nombre) VALUES(?,?,?)", (imei, flota_id, str(gps.get("deviceName") or gps.get("vehicleName") or imei)))
            return jsonify(code=0), 201
        except sqlite3.IntegrityError:
            return jsonify(error="El vehículo ya pertenece a una flota. Quítalo de ella antes de agregarlo a otra."), 409

    @bp.delete("/api/flotas/<int:flota_id>/vehiculos/<imei>")
    def quitar(flota_id, imei):
        with conexion() as db:
            if not db.execute("DELETE FROM flota_vehiculos WHERE flota_id=? AND imei=?", (flota_id, imei)).rowcount:
                return jsonify(error="El vehículo ya no pertenece a esta flota."), 404
        return jsonify(code=0)

    app.register_blueprint(bp)
