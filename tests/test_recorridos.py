import unittest
from unittest.mock import patch

from app import app, rango_recorrido_api, consultar_kilometraje_intervalo


def authenticated_client():
    client = app.test_client()
    with client.session_transaction() as session:
        session["hp_user"] = "test"; session["hp_role"] = "administrador"
    return client


class RecorridosTests(unittest.TestCase):
    def test_horas_locales_se_convierten_a_utc(self):
        self.assertEqual(
            rango_recorrido_api("2026-10-19", "08:00", "09:30"),
            ("2026-10-19 14:00:00", "2026-10-19 15:30:00"),
        )

    def test_horas_invertidas_no_consultan_tracksolid(self):
        with patch("app.llamar_tracksolid") as api:
            response = authenticated_client().get(
                "/api/ruta-dia/123?fecha=2026-10-19&hora_inicio=12:00&hora_fin=10:00"
            )
            self.assertEqual(response.status_code, 400)
            api.assert_not_called()

    def test_intervalo_se_aplica_a_puntos_y_kilometraje(self):
        with patch("app.llamar_tracksolid", side_effect=[
            {"code": 0, "result": []},
            {"code": 0, "result": [], "data": [{"totalMileage": 0}]},
        ]) as api:
            response = authenticated_client().get(
                "/api/ruta-dia/123?fecha=2026-10-19&hora_inicio=08:00&hora_fin=09:30"
            )
            self.assertEqual(response.status_code, 200)
            for call in api.call_args_list:
                self.assertEqual(call.args[1]["begin_time"], "2026-10-19 14:00:00")
                self.assertEqual(call.args[1]["end_time"], "2026-10-19 15:30:00")
            self.assertEqual(response.json["fuenteKilometraje"], "tracksolid")
            self.assertEqual(response.json["kilometros"], 0)

    def test_fallo_de_kilometraje_se_indica_como_estimacion(self):
        with patch("app.llamar_tracksolid", side_effect=[
            {"code": 0, "result": []}, {"code": 1, "message": "unavailable"},
        ]):
            response = authenticated_client().get("/api/ruta-dia/123?fecha=2026-10-19")
            self.assertEqual(response.json["fuenteKilometraje"], "geometrica")
            self.assertTrue(response.json["advertencias"])

    def test_intervalo_entre_fechas_admite_hora_final_menor(self):
        self.assertEqual(
            rango_recorrido_api("2026-10-17", "18:00", "08:00", "2026-10-19"),
            ("2026-10-18 00:00:00", "2026-10-19 14:00:00"),
        )

    def test_fechas_invertidas_no_consultan_api(self):
        with patch("app.llamar_tracksolid") as api:
            for endpoint in ["/api/ruta-dia/123", "/api/kilometraje-dia"]:
                response = authenticated_client().get(endpoint + "?fecha=2026-10-19&fecha_fin=2026-10-18")
                self.assertEqual(response.status_code, 400)
            api.assert_not_called()

    def test_varios_dias_unen_historial_y_consultan_kilometraje_completo(self):
        first = {"gpsTime": "2026-10-17 14:00:00", "lat": 18, "lng": -92}
        last = {"gpsTime": "2026-10-18 15:00:00", "lat": 18.1, "lng": -92.1}
        with patch("app.llamar_tracksolid", side_effect=[
            {"code": 0, "result": [first]},
            {"code": 0, "result": [last, first]},
            {"code": 0, "result": [], "data": [{"imei": "123", "totalMileage": 123400}]},
        ]) as api:
            response = authenticated_client().get("/api/ruta-dia/123?fecha=2026-10-17&fecha_fin=2026-10-18&hora_inicio=08:00&hora_fin=09:30")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["puntos"], [first, last])
            self.assertEqual(response.json["kilometros"], 123.4)
            calls = api.call_args_list
            self.assertEqual(calls[0].args[1]["end_time"], "2026-10-18 13:59:59")
            self.assertEqual(calls[1].args[1]["begin_time"], "2026-10-18 14:00:00")
            self.assertEqual(calls[2].args[1]["begin_time"], "2026-10-17 14:00:00")
            self.assertEqual(calls[2].args[1]["end_time"], "2026-10-18 15:30:00")

    def test_paginacion_no_duplica_total_oficial(self):
        summary = [{"imei": "123", "totalMileage": 6000}]
        with patch("app.llamar_tracksolid", side_effect=[
            {"code": 0, "result": [{"distance": 1000}, {"distance": 2000}], "data": summary},
            {"code": 0, "result": [{"distance": 3000}], "data": summary},
        ]) as api:
            data = consultar_kilometraje_intervalo("123", "inicio", "fin", page_size=2)
            self.assertEqual(len(data["result"]), 3)
            self.assertEqual(data["data"], summary)
            self.assertEqual(api.call_args_list[1].args[1]["start_row"], "2")

    def test_flotas_usan_mismo_intervalo(self):
        with patch("app.mapa_nombres_dispositivos", return_value={"123": {"deviceName": "Unidad", "model": "GPS"}}), patch("app.llamar_tracksolid", return_value={"code": 0, "result": [], "data": [{"imei": "123", "totalMileage": 15000}]}) as api:
            response = authenticated_client().get("/api/kilometraje-dia?fecha=2026-10-17&fecha_fin=2026-10-19&hora_inicio=18:00&hora_fin=08:00")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["resumen"][0]["kilometros"], 15)
            self.assertEqual(api.call_args.args[1]["begin_time"], "2026-10-18 00:00:00")
            self.assertEqual(api.call_args.args[1]["end_time"], "2026-10-19 14:00:00")

    def test_actividad_hoy_devuelve_kilometraje_oficial(self):
        with patch("app.rango_dia_api", return_value=("2026-10-21 06:00:00", "2026-10-21 18:00:00")), patch("app.llamar_tracksolid", return_value={"code": 0, "data": [{"imei": "123", "totalMileage": 9340}], "result": []}) as api:
            response = authenticated_client().get("/api/actividad-hoy/123")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["kilometros"], 9.34)
            self.assertEqual(api.call_args.args[1]["begin_time"], "2026-10-21 06:00:00")
            self.assertEqual(api.call_args.args[1]["end_time"], "2026-10-21 18:00:00")

    def test_actividad_hoy_cero_es_valido(self):
        with patch("app.llamar_tracksolid", return_value={"code": 0, "data": [{"totalMileage": 0}], "result": []}):
            response = authenticated_client().get("/api/actividad-hoy/123")
            self.assertEqual(response.json["kilometros"], 0)

    def test_actividad_hoy_fallida_no_inventa_cero(self):
        with patch("app.llamar_tracksolid", return_value={"code": 1, "message": "unavailable"}):
            response = authenticated_client().get("/api/actividad-hoy/123")
            self.assertEqual(response.status_code, 502)
            self.assertNotIn("kilometros", response.json)


if __name__ == "__main__":
    unittest.main()
