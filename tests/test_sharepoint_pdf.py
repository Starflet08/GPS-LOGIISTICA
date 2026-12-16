import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from sharepoint_pdf import SharePointPDF,SharePointError


class SharePointPDFTests(unittest.TestCase):
    def source(self):
        return SharePointPDF(Path('.'),config={'host':'tenant.sharepoint.com','site':'site-id'})

    def test_unknown_host_rejected_before_graph(self):
        source=self.source()
        with patch.object(source,'graph') as graph:
            for url in ['https://evil.invalid/file','http://tenant.sharepoint.com/file','https://user:password@tenant.sharepoint.com/file']:
                with self.assertRaises(SharePointError):source.resolve(url)
            graph.assert_not_called()

    def test_file_validation_and_resolution_cache(self):
        source=self.source()
        file={'id':'file-id','name':'card.pdf','file':{'mimeType':'application/pdf'},'parentReference':{'driveId':'drive'},'webUrl':'https://tenant.sharepoint.com/sites/SITIO-HP/library/card.pdf'}
        with patch.object(source,'graph',return_value=file) as graph:
            self.assertEqual(source.resolve('https://tenant.sharepoint.com/share')['id'],'file-id')
            source.resolve('https://tenant.sharepoint.com/share');self.assertEqual(graph.call_count,1)
            file['name']='not-a-pdf.html'
            with self.assertRaises(SharePointError):source.resolve('https://tenant.sharepoint.com/other')

    def response(self,status,content=b'',location=''):
        response=Mock();response.status_code=status;response.headers={'Location':location}
        response.iter_content.return_value=[content]
        response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        return response

    def test_token_is_not_forwarded_to_download_url_and_html_is_rejected(self):
        source=self.source()
        item={'drive':'drive','id':'file','name':'card.pdf'}
        redirect=self.response(302,location='https://tenant.sharepoint.com/download')
        content=self.response(200,b'%PDF-1.7\nprivate')
        with patch.object(source,'resolve',return_value=item),patch.object(source,'token',return_value='private-token'),patch('sharepoint_pdf.requests.get',side_effect=[redirect,content]) as get:
            self.assertEqual(source.read('https://tenant.sharepoint.com/share')[0],b'%PDF-1.7\nprivate')
            self.assertEqual(get.call_args_list[0].kwargs['headers'],{'Authorization':'Bearer private-token'})
            self.assertEqual(get.call_args_list[1].kwargs['headers'],{})
        with patch.object(source,'resolve',return_value=item),patch.object(source,'token',return_value='token'),patch('sharepoint_pdf.requests.get',return_value=self.response(200,b'<html>Sign in</html>')):
            with self.assertRaises(SharePointError):source.read('https://tenant.sharepoint.com/share')

    def test_redirect_outside_tenant_is_rejected(self):
        source=self.source()
        with patch.object(source,'resolve',return_value={'drive':'drive','id':'file','name':'card.pdf'}),patch.object(source,'token',return_value='token'),patch('sharepoint_pdf.requests.get',return_value=self.response(302,location='http://127.0.0.1/private')):
            with self.assertRaises(SharePointError):source.read('https://tenant.sharepoint.com/share')

    def test_broken_link_fallback_only_for_verified_name_and_not_permission_denial(self):
        source=self.source();item={'drive':'drive','id':'file','name':'registered.pdf'}
        with patch.object(source,'graph',side_effect=SharePointError('Missing',404)),patch.object(source,'find_named_pdf',return_value=item) as find:
            with self.assertRaises(SharePointError):source.resolve('https://tenant.sharepoint.com/missing')
            find.assert_not_called()
            self.assertEqual(source.resolve('https://tenant.sharepoint.com/missing','registered.pdf'),item)
            find.assert_called_once_with('registered.pdf')
        with patch.object(source,'graph',side_effect=SharePointError('Denied',403)),patch.object(source,'find_named_pdf') as find:
            with self.assertRaises(SharePointError):source.resolve('https://tenant.sharepoint.com/denied','registered.pdf')
            find.assert_not_called()

    def test_folder_lookup_ignores_punctuation_and_rejects_ambiguous_files(self):
        source=self.source();source.config['folder']='Registered folder'
        item={'id':'file','name':'02 Póliza_seguro-CX9585F.pdf','file':{'mimeType':'application/pdf'}}
        with patch.object(source,'graph',return_value={'id':'folder'}),patch.object(source,'collection',side_effect=[[{'id':'drive'}],[item]]):
            self.assertEqual(source.find_named_pdf('02 Poliza seguro CX9585F.pdf')['id'],'file')
        with patch.object(source,'graph',return_value={'id':'folder'}),patch.object(source,'collection',side_effect=[[{'id':'drive'}],[item,{**item,'id':'duplicate'}]]):
            with self.assertRaises(SharePointError) as error:source.find_named_pdf('02 Poliza seguro CX9585F.pdf')
            self.assertEqual(error.exception.status,409)
