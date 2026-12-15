import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from role_permissions import MODULES


class RolePermissionsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous = app.config['ROLE_PERMISSIONS_DB']
        app.config['ROLE_PERMISSIONS_DB'] = str(Path(self.temp.name) / 'permissions.sqlite3')
        self.addCleanup(lambda: app.config.update(ROLE_PERMISSIONS_DB=self.previous))
        self.addCleanup(self.temp.cleanup)
        self.admin_record = patch.object(app.extensions['hp_users_source'], 'command', return_value={'usuario':{'correo':'permissions-admin@example.com','rol':'administrador'}})
        self.admin_record.start(); self.addCleanup(self.admin_record.stop)

    def client(self, role='administrador'):
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(hp_user='permissions-admin@example.com' if role=='administrador' else 'permissions-team@example.com', hp_role=role, hp_csrf='test-csrf')
        return client

    def save(self, values):
        return self.client().put('/api/permisos',json={'permisos':values},headers={'X-CSRF-Token':'test-csrf'})

    def test_permissions_are_admin_only_and_require_csrf(self):
        self.assertEqual(app.test_client().get('/api/permisos').status_code,401)
        for role in ['logistica','direccion','empleado']:
            self.assertEqual(self.client(role).get('/permisos').status_code,403)
            self.assertEqual(self.client(role).get('/api/permisos').status_code,403)
            self.assertEqual(self.client(role).put('/api/permisos',json={}).status_code,403)
        self.assertEqual(self.client().put('/api/permisos',json={}).status_code,403)
        with patch.object(app.extensions['hp_users_source'],'command',return_value={'usuario':None}):
            self.assertEqual(self.client().get('/api/permisos').status_code,403)

    def test_changes_block_existing_sessions_and_direct_api_access(self):
        team=self.client('empleado')
        values=self.client().get('/api/permisos').json['permisos']
        values['empleado'].update(gps=False,control=False,flotas=False)
        self.assertEqual(self.save(values).status_code,200)
        self.assertEqual(team.get('/').location,'/sin-modulos')
        self.assertEqual(team.get('/control-vehicular').status_code,403)
        self.assertEqual(team.get('/api/control-vehicular').status_code,403)
        self.assertEqual(team.get('/api/dispositivos').status_code,403)
        self.assertEqual(team.get('/api/flotas').status_code,403)
        self.assertEqual(team.post('/api/flotas',json={'base':'No crear'}).status_code,403)
        self.assertEqual(team.get('/sin-modulos').status_code,200)
        html=team.get('/sin-modulos').get_data(as_text=True)
        self.assertNotIn('href="/flotas"',html)
        self.assertIn('Configuración',html)
        values['empleado']['control']=True
        self.assertEqual(self.save(values).status_code,200)
        self.assertEqual(team.get('/').location,'/control-vehicular')
        self.assertEqual(team.get('/control-vehicular').status_code,200)

    def test_fleet_filter_and_fleet_admin_have_separate_access(self):
        values=self.client().get('/api/permisos').json['permisos'];values['logistica']['flotas']=False
        self.assertEqual(self.save(values).status_code,200)
        client=self.client('logistica')
        self.assertEqual(client.get('/api/flotas').status_code,200)
        self.assertEqual(client.get('/api/flotas/dispositivos').status_code,403)
        self.assertEqual(client.patch('/api/flotas/1',json={'base':'No cambiar'}).status_code,403)
        self.assertEqual(client.get('/flotas').status_code,403)

    def test_settings_links_stay_visible_on_every_page(self):
        client=self.client()
        for url in ['/','/control-vehicular','/usuarios','/permisos','/flotas']:
            response=client.get(url);self.assertEqual(response.status_code,200,url)
            html=response.get_data(as_text=True)
            self.assertIn('id="btnFlotas"',html,url)
            self.assertIn('href="/usuarios"',html,url)
            self.assertIn('href="/permisos"',html,url)
        self.assertIn('href="/flotas"',client.get('/control-vehicular').get_data(as_text=True))

    def test_cannot_lock_out_admin_or_delegate_admin_only_modules(self):
        values=self.client().get('/api/permisos').json['permisos']
        values['administrador']['gps']=False;self.assertEqual(self.save(values).status_code,400)
        values['administrador']['gps']=True;values['empleado']['usuarios']=True
        self.assertEqual(self.save(values).status_code,400)
        self.assertEqual(self.save({'empleado':{}}).status_code,400)

    def test_unknown_or_missing_role_has_no_modules(self):
        for role in ['', 'superusuario']:
            client=self.client(role)
            self.assertEqual(client.get('/api/dispositivos').status_code,403)
            self.assertEqual(client.get('/api/permisos').status_code,403)


if __name__=='__main__':unittest.main()
