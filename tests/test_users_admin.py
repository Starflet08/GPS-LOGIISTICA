import os
import unittest
from unittest.mock import patch

from app import app
from users_auth import SheetsUsers, User, UserAlreadyExists, UsersUnavailable
from werkzeug.security import check_password_hash


class UsersAdminTests(unittest.TestCase):
    def client(self, role="administrador"):
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(hp_user="admin@example.com", hp_role=role, hp_csrf="test-csrf")
        return client

    def test_authentication_role_and_csrf_checked_before_google(self):
        source = app.extensions["hp_users_source"]
        with patch.object(source, "command") as command, patch.object(source, "create") as create:
            self.assertEqual(app.test_client().post("/api/usuarios", json={}).status_code, 401)
            self.assertEqual(self.client("empleado").post("/api/usuarios", json={}).status_code, 403)
            self.assertEqual(self.client().post("/api/usuarios", json={}).status_code, 403)
            command.assert_not_called(); create.assert_not_called()

    def test_demoted_or_deleted_admin_cannot_create_users(self):
        for record in [None, {"correo":"admin@example.com", "rol":"empleado"}]:
            with patch.object(app.extensions["hp_users_source"], "command", return_value={"usuario":record}), patch.object(app.extensions["hp_users_source"], "create") as create:
                response = self.client().post("/api/usuarios", json={}, headers={"X-CSRF-Token":"test-csrf"})
                self.assertEqual(response.status_code, 403)
                create.assert_not_called()

    def test_success_response_never_contains_password_or_hash(self):
        source = app.extensions["hp_users_source"]
        with patch.object(source, "command", return_value={"usuario":{"correo":"admin@example.com","rol":"administrador"}}), patch.object(source, "create", return_value=User("Prueba", "new@example.com", "direccion")):
            response = self.client().post("/api/usuarios", json={"nombre":"Prueba", "correo":"new@example.com", "password":"password-de-prueba", "rol":"direccion"}, headers={"X-CSRF-Token":"test-csrf"})
            self.assertEqual(response.status_code, 201)
            self.assertNotIn("password", response.get_data(as_text=True))
            self.assertNotIn("hash", response.get_data(as_text=True))
            self.assertEqual(response.json["usuario"]["role"], "direccion")

    def test_duplicate_and_source_errors_reported(self):
        source = app.extensions["hp_users_source"]
        for error, status in [(UserAlreadyExists("Ya existe"),409),(UsersUnavailable("Sin conexión"),503),(ValueError("Rol inválido"),400)]:
            with patch.object(source, "command", return_value={"usuario":{"correo":"admin@example.com","rol":"administrador"}}), patch.object(source,"create",side_effect=error):
                response = self.client().post("/api/usuarios",json={"nombre":"Prueba","correo":"new@example.com","password":"clave-prueba","rol":"empleado"},headers={"X-CSRF-Token":"test-csrf"})
                self.assertEqual(response.status_code,status)

    def test_create_hashes_password_and_requests_atomic_create(self):
        source = SheetsUsers()
        with patch.object(source, "command", side_effect=[{"usuario":None},{"ok":True}]) as command:
            user = source.create("Persona", " NEW@example.com ", "clave-prueba-segura", "dirección")
            params = command.call_args.kwargs
            self.assertTrue(params["crear_solo"])
            self.assertTrue(check_password_hash(params["contrasena_hash"], "clave-prueba-segura"))
            self.assertNotIn("password", params)
            self.assertEqual(user.role,"direccion")
        with patch.object(source,"command",return_value={"usuario":{"correo":"new@example.com"}}) as command:
            with self.assertRaises(UserAlreadyExists): source.create("Persona","new@example.com","clave-prueba-segura","empleado")
            self.assertEqual(command.call_count,1)

    def test_removed_account_existing_session_is_revoked(self):
        client = self.client()
        with patch.dict(os.environ,{"HP_REVOKED_USERS":"admin@example.com"}):
            self.assertEqual(client.get('/api/dispositivos').status_code,401)
            with client.session_transaction() as session:self.assertNotIn('hp_user',session)

    def test_list_exposes_only_public_user_fields(self):
        source=app.extensions['hp_users_source']
        with patch.object(source,'command',return_value={'usuario':{'correo':'admin@example.com','rol':'administrador'}}), patch.object(source,'list_users',return_value=[User('Equipo','team@example.com','empleado')]):
            response=self.client().get('/api/usuarios')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json['usuarios'][0],{'name':'Equipo','email':'team@example.com','role':'empleado'})
            self.assertIn('no-store',response.headers['Cache-Control'])

    def test_management_requires_role_and_csrf(self):
        for method in ['get','patch','delete']:
            self.assertEqual(getattr(self.client('empleado'),method)('/api/usuarios').status_code,403)
        for method in ['patch','delete']:
            self.assertEqual(getattr(self.client(),method)('/api/usuarios',json={}).status_code,403)

    def test_edit_and_delete_revoke_existing_sessions(self):
        source=app.extensions['hp_users_source']; headers={'X-CSRF-Token':'test-csrf'}
        with patch.object(source,'command',return_value={'usuario':{'correo':'admin@example.com','rol':'administrador'}}), patch('users_admin.revision') as revoke:
            with patch.object(source,'update',return_value=User('Cambio','new@example.com','direccion')) as update:
                response=self.client().patch('/api/usuarios',json={'correo_original':'old@example.com','nombre':'Cambio','correo':'new@example.com','rol':'direccion'},headers=headers)
                self.assertEqual(response.status_code,200)
                update.assert_called_once_with('old@example.com','Cambio','new@example.com','direccion','admin@example.com')
                revoke.assert_any_call('old@example.com',revoke=True); revoke.assert_any_call('new@example.com',revoke=True)
            with patch.object(source,'delete') as delete:
                self.assertEqual(self.client().delete('/api/usuarios',json={'correo_original':'old@example.com'},headers=headers).status_code,200)
                delete.assert_called_once_with('old@example.com','admin@example.com')
                self.assertEqual(self.client().delete('/api/usuarios',json={'correo_original':'admin@example.com'},headers=headers).status_code,409)

    def test_password_change_requires_admin_csrf_and_matching_confirmation(self):
        source=app.extensions['hp_users_source']; payload={'correo_original':'team@example.com','password':'nueva-clave-segura','confirmPassword':'nueva-clave-segura'}
        with patch.object(source,'change_password') as change:
            self.assertEqual(app.test_client().put('/api/usuarios/password',json=payload).status_code,401)
            for role in ['empleado','logistica','direccion']:
                self.assertEqual(self.client(role).put('/api/usuarios/password',json=payload).status_code,403)
            self.assertEqual(self.client().put('/api/usuarios/password',json=payload).status_code,403)
            headers={'X-CSRF-Token':'test-csrf'}
            self.assertEqual(self.client().put('/api/usuarios/password',json={**payload,'confirmPassword':'otra'},headers=headers).status_code,400)
            self.assertEqual(self.client().put('/api/usuarios/password',json={**payload,'password':'corta','confirmPassword':'corta'},headers=headers).status_code,400)
            change.assert_not_called()
            with patch.object(source,'command',return_value={'usuario':None}):
                self.assertEqual(self.client().put('/api/usuarios/password',json=payload,headers=headers).status_code,403)
            change.assert_not_called()

    def test_password_change_revokes_sessions_and_own_change_requires_login(self):
        source=app.extensions['hp_users_source']; headers={'X-CSRF-Token':'test-csrf'}
        with patch.object(source,'command',return_value={'usuario':{'correo':'admin@example.com','rol':'administrador'}}), patch.object(source,'change_password') as change, patch('users_admin.revision') as revoke:
            client=self.client(); response=client.put('/api/usuarios/password',json={'correo_original':'admin@example.com','password':'nueva-clave-segura','confirmPassword':'nueva-clave-segura'},headers=headers)
            self.assertEqual(response.status_code,200); self.assertTrue(response.json['iniciar_sesion'])
            change.assert_called_once_with('admin@example.com','nueva-clave-segura','admin@example.com')
            self.assertEqual(revoke.call_count,2)
            self.assertNotIn('nueva-clave-segura',response.get_data(as_text=True))
            with client.session_transaction() as session:self.assertNotIn('hp_user',session)

    def test_password_change_hashes_before_sending_to_google(self):
        source=SheetsUsers()
        with patch.object(source,'command',return_value={'ok':True}) as command:
            source.change_password('team@example.com','nueva-clave-segura','admin@example.com')
            self.assertEqual(command.call_args.args[0],'usuarios_password')
            params=command.call_args.kwargs
            self.assertTrue(check_password_hash(params['contrasena_hash'],'nueva-clave-segura'))
            self.assertNotIn('password',params)

    def test_users_form_and_settings_entry_only_for_administrators(self):
        source=app.extensions["hp_users_source"]
        with patch.object(source,"command",return_value={"usuario":{"correo":"admin@example.com","rol":"administrador"}}):
            html=self.client().get('/usuarios').get_data(as_text=True)
            self.assertIn('id="createUserForm"',html)
            self.assertIn('href="/usuarios"',html)
        self.assertEqual(self.client('empleado').get('/usuarios').status_code,403)


if __name__ == '__main__':unittest.main()
