import unittest
from app import app
class PwaTests(unittest.TestCase):
    def test_manifest_and_icons(self):
        c=app.test_client(); r=c.get('/manifest.json'); self.assertEqual(r.status_code,200); self.assertEqual(r.json['display'],'standalone')
        for icon in r.json['icons']: self.assertEqual(c.get(icon['src']).status_code,200)
    def test_worker_and_private_headers(self):
        c=app.test_client(); r=c.get('/service-worker.js'); self.assertEqual(r.headers['Service-Worker-Allowed'],'/'); self.assertIn('no-cache',r.headers['Cache-Control']); self.assertIn('no-store',c.get('/').headers['Cache-Control']); self.assertIn('no-store',c.get('/api/not-found').headers['Cache-Control'])

    def test_general_login(self):
        from unittest.mock import patch
        from werkzeug.security import generate_password_hash
        c=app.test_client()
        self.assertEqual(c.get('/control-vehicular').status_code,302)
        self.assertEqual(c.get('/api/dispositivos').status_code,401)
        with patch.dict('os.environ', {'HP_AUTH_SOURCE':'env','HP_LOGIN_USER':'test','HP_LOGIN_PASSWORD_HASH':generate_password_hash('test-password')}):
            self.assertEqual(c.post('/login',data={'user':'test','password':'test-password'}).status_code,302)
        self.assertEqual(c.get('/').status_code,302)
        self.assertEqual(c.get('/control-vehicular').status_code,403)
        self.assertEqual(c.get('/sin-modulos').status_code,200)
        with c.session_transaction() as session: csrf=session['hp_csrf']
        self.assertEqual(c.post('/logout',data={'csrf':csrf}).status_code,302)
        self.assertEqual(c.get('/api/dispositivos').status_code,401)
