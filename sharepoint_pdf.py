"""Lectura de PDF con certificado de aplicación; las credenciales nunca llegan al cliente."""
import base64
import hashlib
import json
import os
import re
import ssl
import subprocess
import threading
import time
import uuid
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

# Personalización privada del despliegue; la copia pública elimina estos valores.
DEPLOYMENT = {}


class SharePointError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')


class SharePointPDF:
    def __init__(self, root, config=None):
        self.root = Path(root)
        self.config = dict(DEPLOYMENT if config is None else config)
        for key in ('tenant','client','site','host','folder'):
            self.config[key] = os.getenv('HP_SHAREPOINT_'+key.upper(), '').strip() or self.config.get(key, '')
        self.lock = threading.RLock()
        self.access_token = ''
        self.expires = 0
        self.resolved = {}

    def token(self):
        with self.lock:
            if self.access_token and self.expires > time.monotonic():
                return self.access_token
            tenant, client = self.config['tenant'], self.config['client']
            if not all(re.fullmatch(r'[a-fA-F0-9-]{36}', value) for value in (tenant,client)):
                raise SharePointError('La conexión con Microsoft no está configurada.',503)
            key = self.root/'data'/'sharepoint'/'app.key'
            cert = self.root/'data'/'sharepoint'/'app.crt'
            try:
                der = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding='ascii'))
                now = int(time.time())
                endpoint = f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token'
                header = {'alg':'PS256','typ':'JWT','x5t#S256':b64(hashlib.sha256(der).digest())}
                claims = {'aud':endpoint,'iss':client,'sub':client,'jti':str(uuid.uuid4()),'nbf':now-30,'exp':now+300}
                assertion = '.'.join(b64(json.dumps(value,separators=(',',':')).encode()) for value in (header,claims))
                signature = subprocess.run(['openssl','dgst','-sha256','-sign',str(key),'-sigopt','rsa_padding_mode:pss',
                                            '-sigopt','rsa_pss_saltlen:32'],input=assertion.encode(),capture_output=True,check=True,timeout=10).stdout
                response = requests.post(endpoint,data={'client_id':client,'scope':'https://graph.microsoft.com/.default',
                    'grant_type':'client_credentials','client_assertion_type':'urn:ietf:params:oauth:client-assertion-type:jwt-bearer',
                    'client_assertion':assertion+'.'+b64(signature)},timeout=(5,20),allow_redirects=False)
                if response.status_code != 200:
                    raise SharePointError('Microsoft rechazó el certificado o el consentimiento de la aplicación.',503)
                data = response.json()
                self.access_token = data['access_token']
                self.expires = time.monotonic()+max(0,int(data['expires_in'])-90)
                return self.access_token
            except (OSError,ValueError,KeyError,subprocess.SubprocessError,requests.RequestException) as error:
                raise SharePointError('No se pudo autenticar la conexión privada de Microsoft.',503) from error

    def graph(self, path):
        url = 'https://graph.microsoft.com/v1.0'+path if path.startswith('/') else path
        if not url.startswith('https://graph.microsoft.com/v1.0/'):
            raise SharePointError('Microsoft devolvió una dirección inválida.')
        try:
            response = requests.get(url,headers={'Authorization':'Bearer '+self.token()},timeout=(5,30),allow_redirects=False)
            if response.status_code == 403:
                raise SharePointError('Microsoft no permite leer este documento. Revisa Sites.Selected y el acceso de lectura al sitio.',403)
            if response.status_code == 404:
                raise SharePointError('El documento no se encontró en SharePoint.',404)
            if response.status_code != 200:
                raise SharePointError('SharePoint no pudo devolver el documento.')
            return response.json()
        except (requests.RequestException,ValueError) as error:
            raise SharePointError('No se pudo consultar Microsoft Graph.') from error

    def collection(self, path):
        result = []
        for _ in range(30):
            data = self.graph(path)
            result.extend(data.get('value',[]))
            path = data.get('@odata.nextLink')
            if not path:
                return result
        raise SharePointError('La carpeta contiene demasiados documentos para esta consulta.')

    def find_named_pdf(self, name):
        """Recupera un enlace roto solo si el nombre registrado coincide de forma única."""
        matches=[]
        def normalized(value):
            return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFD',value).casefold())
        folder=quote(self.config.get('folder',''),safe='/')
        if not folder or not name.lower().endswith('.pdf'):
            raise SharePointError('No existe una referencia de archivo para recuperar este enlace.',404)
        drives=self.collection('/sites/'+quote(self.config['site'],safe=',')+'/drives?$select=id')
        for drive in drives:
            prefix='/drives/'+quote(drive['id'],safe='')
            try:
                root=self.graph(prefix+'/root:/'+folder+'?$select=id')
            except SharePointError as error:
                if error.status==404:continue
                raise
            pending=[root['id']];visited=set()
            while pending:
                folder_id=pending.pop()
                if folder_id in visited:continue
                visited.add(folder_id)
                if len(visited)>100:
                    raise SharePointError('No se pudo identificar el archivo dentro de la carpeta.',404)
                items=self.collection(prefix+'/items/'+quote(folder_id,safe='')+'/children?$select=id,name,file,folder')
                for item in items:
                    if 'folder' in item:pending.append(item['id'])
                    elif item.get('file') and normalized(item.get('name',''))==normalized(name):
                        matches.append({'drive':drive['id'],'id':item['id'],'name':item['name']})
        if not matches:
            raise SharePointError('El enlace no funciona y el archivo registrado no se encontró en la carpeta autorizada.',404)
        if len(matches)>1:
            raise SharePointError('Hay varios PDF con el nombre registrado. Actualiza el enlace en la hoja.',409)
        return matches[0]

    def resolve(self, source_url, fallback_name=None):
        parsed = urlsplit(source_url)
        if parsed.scheme != 'https' or parsed.hostname != self.config['host'] or parsed.username or parsed.password:
            raise SharePointError('Este enlace no pertenece al sitio autorizado de SharePoint.',400)
        with self.lock:
            cached = self.resolved.get(source_url)
            if cached and cached[0] > time.monotonic():
                return cached[1]
        # Se consulta metadata de solo lectura; no se canjean enlaces ni se amplían permisos.
        try:
            data = self.graph('/shares/u!'+b64(source_url.encode())+'/driveItem?$select=id,name,file,parentReference,webUrl')
        except SharePointError as error:
            if error.status!=404 or not fallback_name:raise
            result=self.find_named_pdf(fallback_name)
            with self.lock:self.resolved[source_url]=(time.monotonic()+300,result)
            return result
        drive = data.get('parentReference',{}).get('driveId')
        if not drive or not data.get('id') or not data.get('file') or not str(data.get('name','')).lower().endswith('.pdf'):
            raise SharePointError('El enlace no corresponde a un archivo PDF.',415)
        location = urlsplit(data.get('webUrl',''))
        if location.hostname != self.config['host'] or not location.path.lower().startswith('/sites/sitio-hp/'):
            raise SharePointError('El documento está fuera del sitio autorizado.',403)
        result = {'drive':drive,'id':data['id'],'name':data['name']}
        with self.lock:
            self.resolved[source_url] = (time.monotonic()+300,result)
        return result

    def read(self, source_url, record_key=None):
        fallback_name=self.config.get('fallback_names',{}).get(record_key)
        item = self.resolve(source_url,fallback_name=fallback_name)
        endpoint = 'https://graph.microsoft.com/v1.0/drives/'+quote(item['drive'],safe='')+'/items/'+quote(item['id'],safe='')+'/content'
        headers = {'Authorization':'Bearer '+self.token()}
        try:
            for _ in range(6):
                with requests.get(endpoint,headers=headers,timeout=(5,40),allow_redirects=False,stream=True) as response:
                    if response.status_code in (301,302,303,307,308):
                        endpoint = response.headers.get('Location','')
                        parsed = urlsplit(endpoint)
                        if parsed.scheme!='https' or parsed.hostname!=self.config['host'] or parsed.username or parsed.password:
                            raise SharePointError('SharePoint devolvió una descarga fuera del sitio autorizado.')
                        headers = {}
                        continue
                    if response.status_code!=200:
                        raise SharePointError('SharePoint no pudo descargar el PDF.')
                    content=bytearray()
                    for chunk in response.iter_content(65536):
                        content.extend(chunk)
                        if len(content)>25*1024*1024:
                            raise SharePointError('El PDF supera el límite de 25 MB.',413)
                    if not bytes(content[:1024]).lstrip().startswith(b'%PDF-'):
                        raise SharePointError('Microsoft devolvió una respuesta que no es un PDF.',415)
                    return bytes(content), item['name']
            raise SharePointError('SharePoint devolvió demasiadas redirecciones.')
        except requests.RequestException as error:
            raise SharePointError('No se pudo descargar el documento desde SharePoint.') from error
