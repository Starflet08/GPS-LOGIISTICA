import os
import unittest
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app import app
from users_auth import SheetsUsers, User, UsersUnavailable


class UsersAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "clave-de-prueba-usuarios"
        cls.password_hash = generate_password_hash(cls.password)

    def record(self, **changes):
        return {"usuario": {"nombre": "Usuario de prueba", "correo": "test@example.com",
                            "contrasena_hash": self.password_hash, "rol": "administrador", **changes}}

    def test_verified_identity_and_all_four_roles(self):
        source = SheetsUsers()
        for role, expected in [("administrador", "administrador"), ("logística", "logistica"),
                               ("dirección", "direccion"), ("empleado", "empleado")]:
            with patch.object(source, "command", return_value=self.record(rol=role)) as query:
                user = source.authenticate(" Test@Example.com ", self.password)
                self.assertEqual(user.role, expected)
                self.assertEqual(user.email, "test@example.com")
                query.assert_called_once_with("usuarios_buscar", correo="test@example.com")
                self.assertFalse(hasattr(user, "password"))

    def test_password_wrong_missing_user_invalid_role_and_plaintext_rejected(self):
        source = SheetsUsers()
        for record, password in [(self.record(), "incorrecta"), ({"usuario": None}, self.password),
                                 (self.record(rol="superusuario"), self.password),
                                 (self.record(contrasena_hash=self.password), self.password),
                                 (self.record(correo="otro@example.com"), self.password)]:
            with patch.object(source, "command", return_value=record):
                self.assertIsNone(source.authenticate("test@example.com", password))

    def test_each_login_reads_google_without_reusing_password_records(self):
        source = SheetsUsers()
        with patch.object(source, "command", side_effect=[self.record(), {"usuario": None}]) as query:
            self.assertIsNotNone(source.authenticate("test@example.com", self.password))
            self.assertIsNone(source.authenticate("test@example.com", self.password))
            self.assertEqual(query.call_count, 2)

    def test_sheets_login_stores_name_and_role_without_hash(self):
        client = app.test_client()
        with patch.dict(os.environ, {"HP_AUTH_SOURCE": "sheets"}), patch.object(
                app.extensions["hp_users_source"], "authenticate",
                return_value=User("Usuario de prueba", "test@example.com", "logistica")):
            self.assertEqual(client.post("/login", data={"user": "test@example.com", "password": "prueba"}).status_code, 302)
        with client.session_transaction() as session:
            self.assertEqual(session["hp_name"], "Usuario de prueba")
            self.assertEqual(session["hp_role"], "logistica")
            self.assertIn("hp_csrf", session)
            self.assertNotIn("password", session)
            self.assertNotIn(self.password_hash, str(session))

    def test_sheets_failure_never_falls_back_to_old_environment_account(self):
        for result in [None, UsersUnavailable("Conexión no disponible")]:
            client = app.test_client()
            behavior = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
            with patch.dict(os.environ, {"HP_AUTH_SOURCE": "sheets", "HP_LOGIN_USER": "test@example.com",
                                         "HP_LOGIN_PASSWORD_HASH": self.password_hash}), patch.object(
                    app.extensions["hp_users_source"], "authenticate", **behavior):
                response = client.post("/login", data={"user": "test@example.com", "password": self.password})
                self.assertEqual(response.status_code, 200)
                with client.session_transaction() as session:
                    self.assertNotIn("hp_user", session)

    def test_google_transport_keeps_token_in_post_body_not_url(self):
        source = SheetsUsers()
        with patch.dict(os.environ, {"HP_USERS_API_URL": "https://script.google.com/macros/s/test/exec",
                                     "HP_USERS_API_TOKEN": "private-test-token"}), patch("users_auth.requests.post") as post:
            post.return_value.json.return_value = {"usuario": None}
            source.command("usuarios_buscar", correo="test@example.com")
            self.assertNotIn("private-test-token", post.call_args.args[0])
            self.assertEqual(post.call_args.kwargs["json"]["token"], "private-test-token")


if __name__ == "__main__":
    unittest.main()
