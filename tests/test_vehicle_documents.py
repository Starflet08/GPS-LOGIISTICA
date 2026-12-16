import unittest
from unittest.mock import Mock, patch

from app import app
from control_vehicular import SourceError
from vehicle_documents import normalize_documents, fetch_documents, safe_document_url


class DocumentTests(unittest.TestCase):
    def test_links_minimal_fields_and_duplicate_units(self):
        row={'unidad':'U 01','tarjeta':'001234','poliza':'000567','tarjeta_url':'https://example.com/card.pdf',
             'poliza_url':'javascript:alert(1)','privado':'no devolver'}
        result=normalize_documents([row])
        self.assertEqual(result[0]['unidad'],'U-01')
        self.assertEqual(result[0]['tarjeta'],'001234')
        self.assertEqual(result[0]['poliza_url'],'')
        self.assertNotIn('privado',result[0])
        with self.assertRaises(SourceError):normalize_documents([row,row])
        for url in ['http://example.com','javascript:alert(1)','https://user:secret@example.com','https://example.com/\nfile']:
            self.assertEqual(safe_document_url(url),'')

    def test_private_action_and_source_failure(self):
        response=Mock();response.json.return_value={'documentos':[]}
        with patch('vehicle_documents.requests.post',return_value=response) as post:
            self.assertEqual(fetch_documents('https://script.google.com/macros/s/test/exec','secret')['documentos'],[])
            self.assertEqual(post.call_args.kwargs['json'],{'accion':'documentos_leer','token':'secret'})
            response.json.return_value={'error':True}
            with self.assertRaises(SourceError):fetch_documents('https://script.google.com/macros/s/test/exec','secret')

    def test_login_role_fresh_query_and_no_browser_cache(self):
        source=app.extensions['documents_source']
        with patch.object(source,'get',return_value=({'documentos':[]},{'desactualizado':False})) as get:
            self.assertEqual(app.test_client().get('/api/documentos-vehiculos').status_code,401)
            client=app.test_client()
            with client.session_transaction() as session:session.update(hp_user='documents-test@example.com',hp_role='unknown')
            self.assertEqual(client.get('/api/documentos-vehiculos').status_code,403)
            get.assert_not_called()
            with client.session_transaction() as session:session['hp_role']='administrador'
            response=client.get('/api/documentos-vehiculos?actualizar=inicial')
            self.assertEqual(response.status_code,200)
            self.assertTrue(get.call_args.kwargs['force'])
            self.assertIn('no-store',response.headers['Cache-Control'])

    def test_pdf_requires_access_uses_only_registered_link_and_supports_download(self):
        source=app.extensions['documents_source']
        pdf=app.extensions['sharepoint_pdf']
        client=app.test_client()
        path='/api/documentos-vehiculos/U-01/tarjeta/pdf'
        self.assertEqual(client.get(path).status_code,401)
        with client.session_transaction() as session:session.update(hp_user='documents-test@example.com',hp_role='unknown')
        self.assertEqual(client.get(path).status_code,403)
        with client.session_transaction() as session:session['hp_role']='administrador'
        rows={'documentos':[{'unidad':'U-01','tarjeta_url':'https://example.com/private.pdf'}]}
        with patch.object(source,'get',return_value=(rows,{})),patch.object(pdf,'read',return_value=(b'%PDF-1.7\nprivate','card.pdf')) as read:
            response=client.get(path+'?url=https://untrusted.invalid')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,'application/pdf')
            self.assertIn('inline',response.headers['Content-Disposition'])
            self.assertIn('no-store',response.headers['Cache-Control'])
            read.assert_called_with('https://example.com/private.pdf',record_key='U-01/tarjeta')
            self.assertEqual(client.get('/api/documentos-vehiculos/U-02/tarjeta/pdf').status_code,404)
            self.assertEqual(client.get('/api/documentos-vehiculos/U-01/otro/pdf').status_code,404)
            self.assertIn('attachment',client.get(path+'?descargar=1').headers['Content-Disposition'])
            viewer=client.get('/api/documentos-vehiculos/U-01/tarjeta/visor')
            self.assertEqual(viewer.status_code,200)
            self.assertIn('pdf-viewer.js',viewer.get_data(as_text=True))


if __name__=='__main__':unittest.main()
