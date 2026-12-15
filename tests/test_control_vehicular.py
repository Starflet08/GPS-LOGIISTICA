import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app import app
from control_vehicular import CALLBACK, DashboardSource, SourceError, fetch_dashboard

DATA = {"flotilla": [["UNIDAD_ID", "ESTADO_UNIDAD"], ["U-01", "Disponible"]]}


class SourceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.now = 1000

    def source(self, fetcher):
        return DashboardSource(self.directory, fetcher, clock=lambda: self.now)

    def test_first_load_cache_and_disk_reuse(self):
        fetcher = Mock(return_value=DATA)
        source = self.source(fetcher)
        data, meta = source.get("https://source")
        self.assertEqual(data, DATA)
        self.assertFalse(meta["desactualizado"])
        source.get("https://source")
        self.assertEqual(fetcher.call_count, 1)
        second = self.source(fetcher)
        self.assertEqual(second.get("https://source")[0], DATA)
        self.assertEqual(fetcher.call_count, 1)

    def test_explicit_refresh_shares_one_request_and_keeps_previous_data_visible(self):
        started, release = threading.Event(), threading.Event()
        calls = []

        def fetch(url, token):
            calls.append(url)
            if len(calls) > 1:
                started.set()
                release.wait(3)
                return {"flotilla": [["UNIDAD_ID"], ["U-02"]]}
            return DATA

        source = self.source(fetch)
        source.get("https://source")
        self.now += 61
        data, meta = source.get("https://source", refresh=True, wait_seconds=0)
        self.assertEqual(data, DATA)
        self.assertTrue(meta["actualizando"])
        self.assertTrue(meta["desactualizado"])
        self.assertTrue(started.wait(1))
        for _ in range(10):
            source.get("https://source")
        self.assertEqual(len(calls), 2, "Una sola consulta de Google por actualización")
        release.set()
        next(iter(source.entries.values())).done.wait(2)
        self.assertEqual(source.get("https://source")[0]["flotilla"][1], ["U-02"])

    def test_source_failure_preserves_old_timestamp_and_uses_retry_cooldown(self):
        fetcher = Mock(side_effect=[DATA, SourceError("Permisos", "permisos_google")])
        source = self.source(fetcher)
        source.get("https://source")
        self.now += 61
        source.get("https://source", refresh=True)
        next(iter(source.entries.values())).done.wait(2)
        data, meta = source.get("https://source")
        self.assertEqual(data, DATA)
        self.assertEqual(meta["antiguedad_segundos"], 61)
        self.assertEqual(meta["codigo"], "permisos_google")
        self.assertFalse(meta["actualizando"])
        self.assertEqual(fetcher.call_count, 2)

    def test_no_data_failure_is_fast_and_does_not_repeat_for_each_browser(self):
        fetcher = Mock(side_effect=SourceError("Permisos", "permisos_google"))
        source = self.source(fetcher)
        for _ in range(5):
            data, meta = source.get("https://source")
            self.assertIsNone(data)
            self.assertEqual(meta["codigo"], "permisos_google")
        self.assertEqual(fetcher.call_count, 1)

    def test_new_source_or_token_cannot_reuse_another_sources_data(self):
        fetcher = Mock(side_effect=[DATA, SourceError("Sin acceso")])
        source = self.source(fetcher)
        source.get("https://source", "first")
        self.assertIsNone(source.get("https://source", "second")[0])

    def test_manual_update_retries_immediately_after_google_is_fixed(self):
        fetcher = Mock(side_effect=[SourceError("Permisos"), DATA])
        source = self.source(fetcher)
        self.assertIsNone(source.get("https://source")[0])
        self.assertEqual(source.get("https://source", force=True)[0], DATA)
        self.assertEqual(fetcher.call_count, 2)

    def test_opening_stale_dashboard_never_starts_a_google_request(self):
        fetcher = Mock(return_value=DATA)
        source = self.source(fetcher)
        source.get("https://source")
        self.now += 3600
        for _ in range(4):
            self.assertEqual(source.peek("https://source")[0], DATA)
            data, meta = source.get("https://source")
            self.assertEqual(data, DATA)
            self.assertFalse(meta["actualizando"])
            self.assertTrue(meta["desactualizado"])
        self.assertEqual(fetcher.call_count, 1)

    def test_automatic_refresh_is_deduplicated_within_a_minute(self):
        fetcher = Mock(return_value=DATA)
        source = self.source(fetcher)
        source.get("https://source")
        self.now += 59
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 1)
        self.now += 1
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 2)
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 2)

    def test_entering_again_forces_new_data_even_with_a_recent_snapshot(self):
        new_data = {"flotilla": [["UNIDAD_ID"], ["U-02"]]}
        fetcher = Mock(side_effect=[DATA, new_data])
        source = self.source(fetcher)
        source.get("https://source")
        self.now += 1
        data, metadata = source.get("https://source", force=True)
        self.assertEqual(data, new_data)
        self.assertFalse(metadata["actualizando"])
        self.assertEqual(fetcher.call_count, 2)

    def test_minute_refresh_does_not_skip_due_to_network_timing_jitter(self):
        fetcher = Mock(return_value=DATA)
        source = self.source(fetcher)
        source.get("https://source")
        self.now += 59.9
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 2)
        self.now += 0.1
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 2, "El margen no permite consultas duplicadas")

    def test_timestamp_only_changes_do_not_change_render_revision(self):
        self.assertEqual(DashboardSource._revision({**DATA, "actualizado": "first"}),
                         DashboardSource._revision({**DATA, "actualizado": "second"}))

    def test_slow_google_response_does_not_skip_the_next_minute(self):
        def fetch(url, token):
            self.now += 14
            return DATA
        fetcher = Mock(side_effect=fetch)
        source = self.source(fetcher)
        source.get("https://source")
        self.now = 1060
        source.get("https://source", refresh=True)
        self.now = 1120
        source.get("https://source", refresh=True)
        self.assertEqual(fetcher.call_count, 3, "El minuto se mide desde el inicio de la consulta, sin sumar la espera de Google")


class TransportTests(unittest.TestCase):
    def response(self, text, content_type="application/json", url="https://script.googleusercontent.com/macros/echo"):
        response = Mock(url=url, status_code=200, headers={"Content-Type": content_type})
        response.iter_content.return_value = [text.encode()]
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response

    def test_json_and_jsonp_without_executing_remote_code(self):
        for body in [json.dumps(DATA), CALLBACK + "(" + json.dumps(DATA) + ");"]:
            with patch("control_vehicular.requests.get", return_value=self.response(body)) as get:
                self.assertEqual(fetch_dashboard("https://source", "secret"), DATA)
                self.assertEqual(get.call_args.kwargs["params"]["token"], "secret")
        with patch("control_vehicular.requests.get", return_value=self.response("unexpected({});")):
            with self.assertRaises(SourceError):
                fetch_dashboard("https://source")

    def test_google_login_is_reported_as_permissions_instead_of_waiting_45_seconds(self):
        response = self.response("<html>login</html>", "text/html", "https://accounts.google.com/v3/signin/")
        with patch("control_vehicular.requests.get", return_value=response):
            with self.assertRaises(SourceError) as result:
                fetch_dashboard("https://source")
        self.assertEqual(result.exception.code, "permisos_google")
        response.iter_content.assert_not_called()

    def test_endpoint_auth_and_explicit_error(self):
        client = app.test_client()
        self.assertEqual(client.get("/api/control-vehicular").status_code, 401)
        with client.session_transaction() as session:
            session["hp_user"] = "test"; session["hp_role"] = "administrador"
        source = app.extensions["control_vehicular_source"]
        with patch.object(source, "get", return_value=(DATA, {"actualizando": False})):
            response = client.get("/api/control-vehicular")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["flotilla"], DATA["flotilla"])
            self.assertIn("no-store", response.headers["Cache-Control"])
        with patch.object(source, "get", return_value=(None, {"actualizando": False, "error": "Revisa permisos", "codigo": "permisos_google"})):
            response = client.get("/api/control-vehicular")
            self.assertEqual(response.status_code, 502)
            self.assertEqual(response.json["codigo"], "permisos_google")

    def test_initial_stream_delivers_saved_data_before_waiting_for_google(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session["hp_user"] = "test"; session["hp_role"] = "administrador"
        source = app.extensions["control_vehicular_source"]
        new_data = {"flotilla": [["UNIDAD_ID"], ["U-02"]]}
        with patch.object(source, "peek", return_value=(DATA, {"revision": "old"})), patch.object(
                source, "get", return_value=(new_data, {"revision": "new", "actualizando": False})) as get:
            response = client.get("/api/control-vehicular?actualizar=inicial", buffered=False)
            self.assertEqual(response.mimetype, "application/x-ndjson")
            chunks = iter(response.response)
            first = json.loads(next(chunks))
            self.assertEqual(first["flotilla"], DATA["flotilla"])
            self.assertTrue(first["_conexion"]["actualizando"])
            get.assert_not_called()
            last = json.loads(next(chunks))
            self.assertEqual(last["flotilla"], new_data["flotilla"])
            self.assertFalse(last["_conexion"]["actualizando"])
            self.assertTrue(get.call_args.kwargs["force"])
            self.assertNotIn("refresh", get.call_args.kwargs)
            response.close()

    def test_initial_stream_without_saved_data_reports_source_failure(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session["hp_user"] = "test"; session["hp_role"] = "administrador"
        source = app.extensions["control_vehicular_source"]
        metadata = {"error": "Permisos de Google", "codigo": "permisos_google"}
        with patch.object(source, "peek", return_value=(None, metadata)), patch.object(
                source, "get", return_value=(None, metadata)):
            response = client.get("/api/control-vehicular?actualizar=inicial")
            self.assertEqual(json.loads(response.data)["error"], "Permisos de Google")

    def test_initial_page_embeds_snapshot_without_a_refresh(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session["hp_user"] = "test"; session["hp_role"] = "administrador"
        source = app.extensions["control_vehicular_source"]
        with patch.object(source, "peek", return_value=(DATA, {"actualizando": False})), patch.object(source, "get") as get:
            response = client.get("/control-vehicular")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'id="controlInitialData"', response.data)
            self.assertIn(b'U-01', response.data)
            get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
