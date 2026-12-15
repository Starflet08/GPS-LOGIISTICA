import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app import app
from control_vehicular import DashboardSource, SourceError
from fuel_levels import fetch_fuel, normalize_fuel_table


TABLE = [['UNIDAD_ID','TANQUE_LLEGADA'],['U-01','1/2'],['U-06','0'],['U-07','']]


class FuelTests(unittest.TestCase):
    def client(self, role='administrador'):
        client=app.test_client()
        with client.session_transaction() as session:
            session.update(hp_user='fuel-test@example.com',hp_role=role)
        return client

    def test_unit_keys_zero_and_missing_are_distinct(self):
        data=normalize_fuel_table(TABLE)
        self.assertEqual(data[1],{'unidad':'U-06','tanque':'0'})
        self.assertEqual(data[2]['tanque'],'')
        with self.assertRaises(SourceError):normalize_fuel_table(TABLE+[TABLE[1]])
        with self.assertRaises(SourceError):normalize_fuel_table([['OTRO'],['1/2']])

    def test_private_post_and_minimal_public_payload(self):
        response=Mock();response.json.return_value={'combustible':TABLE,'actualizado':'2026-12-15'}
        with patch('fuel_levels.requests.post',return_value=response) as post:
            data=fetch_fuel('https://script.google.com/macros/s/test/exec','private-token')
            self.assertEqual(post.call_args.kwargs['json'],{'accion':'combustible_leer','token':'private-token'})
            self.assertEqual(data['combustible'][0],{'unidad':'U-01','tanque':'1/2'})
        with self.assertRaises(SourceError):fetch_fuel('https://untrusted.invalid','private-token')

    def test_fuel_cache_survives_new_source_instance(self):
        with tempfile.TemporaryDirectory() as directory:
            data={'combustible':normalize_fuel_table(TABLE)}
            source=DashboardSource(Path(directory),fetcher=lambda *args:data,table_key='combustible')
            self.assertEqual(source.get('test','token',force=True)[0],data)
            second=DashboardSource(Path(directory),table_key='combustible')
            self.assertEqual(second.peek('test','token')[0],data)

    def test_api_requires_login_and_module_permissions(self):
        source=app.extensions['fuel_source']
        with patch.object(source,'get',return_value=({'combustible':normalize_fuel_table(TABLE)},{'desactualizado':False})) as get:
            self.assertEqual(app.test_client().get('/api/combustible').status_code,401)
            self.assertEqual(self.client('unknown').get('/api/combustible').status_code,403)
            get.assert_not_called()
            response=self.client().get('/api/combustible?actualizar=inicial')
            self.assertEqual(response.status_code,200)
            self.assertTrue(get.call_args.kwargs['force'])
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertNotIn('token',response.get_data(as_text=True))


if __name__=='__main__':unittest.main()
