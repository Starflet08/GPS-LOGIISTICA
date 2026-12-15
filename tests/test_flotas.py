import tempfile
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from flotas import register_fleets
from app import app as dashboard


def authenticated_client():
    client = dashboard.test_client()
    with client.session_transaction() as session:
        session["hp_user"] = "test"; session["hp_role"] = "administrador"
    return client


class FlotasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True, FLEETS_DB=str(Path(self.temp.name) / "flotas.sqlite3"))
        register_fleets(self.app, lambda: [{"imei": "123", "deviceName": "U-01"}, {"imei": "456", "deviceName": "U-02"}])
        self.client = self.app.test_client()

    def create(self, nombre="Operaciones"):
        response = self.client.post("/api/flotas", json={"base": nombre})
        self.assertEqual(response.status_code, 201)
        return response.json["id"]

    def test_crear_editar_y_persistir_entre_clientes(self):
        fleet = self.create()
        self.assertEqual(self.client.patch(f"/api/flotas/{fleet}", json={"base": "Base Norte"}).status_code, 200)
        other = self.app.test_client().get("/api/flotas").json
        self.assertEqual(other["flotas"][0]["nombre"], "Base Norte")
        self.assertEqual(other["flotas"][0]["base"], "Base Norte")
        self.assertNotIn("estados", other)

    def test_un_vehiculo_solo_puede_pertenecer_a_una_flota(self):
        a, b = self.create("A"), self.create("B")
        self.assertEqual(self.client.post(f"/api/flotas/{a}/vehiculos", json={"imei": "123"}).status_code, 201)
        self.assertEqual(self.client.post(f"/api/flotas/{b}/vehiculos", json={"imei": "123"}).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/flotas/{b}/vehiculos/123").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/flotas/{a}/vehiculos/123").status_code, 200)
        self.assertEqual(self.client.post(f"/api/flotas/{b}/vehiculos", json={"imei": "123"}).status_code, 201)

    def test_dos_asignaciones_simultaneas_no_duplican_el_vehiculo(self):
        ids = [self.create("A"), self.create("B")]
        def assign(fleet):
            return self.app.test_client().post(f"/api/flotas/{fleet}/vehiculos", json={"imei": "123"}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(assign, ids)), [201, 409])

    def test_eliminar_flota_libera_vehiculos(self):
        a, b = self.create("A"), self.create("B")
        self.client.post(f"/api/flotas/{a}/vehiculos", json={"imei": "123"})
        self.assertEqual(self.client.delete(f"/api/flotas/{a}").status_code, 200)
        self.assertEqual(self.client.post(f"/api/flotas/{b}/vehiculos", json={"imei": "123"}).status_code, 201)

    def test_rechaza_datos_invalidos_y_vehiculos_desconocidos(self):
        for data in [[], {"base": 12}, {"base": ""}, {"base": " "}, {"base": "A" * 81}]:
            self.assertEqual(self.client.post("/api/flotas", json=data).status_code, 400)
        fleet = self.create()
        self.assertEqual(self.client.post(f"/api/flotas/{fleet}/vehiculos", json={"imei": "999"}).status_code, 400)
        self.assertEqual(self.client.post("/api/flotas/999/vehiculos", json={"imei": "123"}).status_code, 404)

    def test_nombres_de_base_duplicados_se_rechazan(self):
        self.create("Operaciones")
        self.assertEqual(self.client.post("/api/flotas", json={"base": "operaciones"}).status_code, 409)
        self.create("Otra base")

    def test_resumen_filtra_por_flota_y_sin_flota(self):
        fleet = self.create()
        self.client.post(f"/api/flotas/{fleet}/vehiculos", json={"imei": "123"})
        previous = dashboard.config["FLEETS_DB"]
        dashboard.config["FLEETS_DB"] = self.app.config["FLEETS_DB"]
        self.addCleanup(dashboard.config.__setitem__, "FLEETS_DB", previous)
        devices = {"123": {"deviceName": "A", "model": "GPS"}, "456": {"deviceName": "B", "model": "GPS"}}
        with patch("app.mapa_nombres_dispositivos", return_value=devices), patch("app.llamar_tracksolid", return_value={"code": 0, "result": [], "data": []}) as api:
            for filter_id, expected in [(str(fleet), "123"), ("sin-flota", "456")]:
                response = authenticated_client().get(f"/api/kilometraje-dia?fecha=2026-10-19&flota_id={filter_id}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual([item["imei"] for item in response.json["resumen"]], [expected])
                self.assertEqual(api.call_args.args[1]["imeis"], expected)

    def test_flotas_anteriores_conservan_nombre_id_y_vehiculos(self):
        db = sqlite3.connect(self.app.config["FLEETS_DB"])
        db.executescript("""
            CREATE TABLE flotas (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL COLLATE NOCASE, estado TEXT NOT NULL, UNIQUE(estado,nombre));
            CREATE TABLE flota_vehiculos (imei TEXT PRIMARY KEY, flota_id INTEGER NOT NULL REFERENCES flotas(id) ON DELETE CASCADE, nombre TEXT NOT NULL);
            INSERT INTO flotas(id,nombre,estado) VALUES(7,'Plaza bugambilia','Tabasco');
            INSERT INTO flota_vehiculos VALUES('123',7,'U-01');
        """)
        db.commit(); db.close()
        fleets = self.client.get("/api/flotas").json["flotas"]
        self.assertEqual(fleets[0]["id"], 7)
        self.assertEqual(fleets[0]["base"], "Plaza bugambilia")
        self.assertEqual(fleets[0]["vehiculos"][0]["imei"], "123")
        self.assertEqual(self.client.patch("/api/flotas/7", json={"base": "Base Bugambilia"}).status_code, 200)
        other = self.create("Almacén central")
        self.assertEqual(self.client.post(f"/api/flotas/{other}/vehiculos", json={"imei": "123"}).status_code, 409)
