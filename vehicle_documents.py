"""Documentos por unidad, obtenidos mediante la conexión privada de Google."""
import os
import re
import io
from pathlib import Path
from urllib.parse import urlsplit

import requests
from flask import abort, jsonify, request, render_template, send_file
from control_vehicular import DashboardSource, SourceError, DEFAULT_URL
from sharepoint_pdf import SharePointPDF, SharePointError


def safe_document_url(value):
    value = str(value or '').strip()
    try:
        parsed = urlsplit(value)
        if parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password and not any(ord(c)<32 for c in value):
            return value
    except ValueError:
        pass
    return ''


def normalize_documents(rows):
    if not isinstance(rows, list):
        raise SourceError('Google no devolvió los documentos de las unidades.')
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise SourceError('El bloque de documentos tiene un formato inválido.')
        match = re.fullmatch(r'U[\s-]*0*(\d+)', str(row.get('unidad', '')).strip().upper())
        if not match:
            continue
        unit = 'U-' + match[1].zfill(2)
        if unit in seen:
            raise SourceError('Hay unidades duplicadas en CONTROL_DOCUMENTACION.')
        seen.add(unit)
        result.append({'unidad':unit, **{key:str(row.get(key) or '').strip() for key in ('tarjeta','poliza')},
                       **{key:safe_document_url(row.get(key)) for key in ('tarjeta_url','poliza_url')}})
    return result


def fetch_documents(url, token):
    if not token or not url.startswith('https://script.google.com/macros/s/'):
        raise SourceError('Falta configurar la conexión privada de documentos.')
    try:
        response = requests.post(url, json={'accion':'documentos_leer','token':token}, timeout=(4,25))
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        raise SourceError('No se pudieron actualizar los documentos desde Google.') from error
    if not isinstance(data, dict) or data.get('error'):
        raise SourceError('No se pudo leer CONTROL_DOCUMENTACION.')
    return {'documentos':normalize_documents(data.get('documentos')), 'actualizado':data.get('actualizado')}


def register_vehicle_documents(app):
    source = DashboardSource(Path(app.root_path)/'data'/'documents-cache', fetcher=fetch_documents, table_key='documentos')
    app.extensions['documents_source'] = source
    pdf_source = SharePointPDF(app.root_path)
    app.extensions['sharepoint_pdf'] = pdf_source

    def connection():
        url = os.getenv('HP_USERS_API_URL','').strip() or os.getenv('CONTROL_VEHICULAR_API_URL','').strip() or DEFAULT_URL
        token = os.getenv('HP_USERS_API_TOKEN','').strip() or os.getenv('CONTROL_VEHICULAR_API_TOKEN','').strip()
        return url, token

    @app.get('/api/documentos-vehiculos/<unit>/<kind>/visor')
    def document_viewer(unit,kind):
        if not re.fullmatch(r'U-\d{2,}',unit) or kind not in {'tarjeta','poliza'}:
            abort(404)
        return render_template('document_viewer.html',pdf_url=f'/api/documentos-vehiculos/{unit}/{kind}/pdf')

    @app.get('/api/documentos-vehiculos/<unit>/<kind>/pdf')
    def document_pdf(unit,kind):
        if not re.fullmatch(r'U-\d{2,}',unit) or kind not in {'tarjeta','poliza'}:
            abort(404)
        data, metadata = source.get(*connection(),refresh=True)
        if data is None:
            return jsonify(error='No se pudo consultar el documento de la unidad.'),503
        row = next((row for row in data['documentos'] if row['unidad']==unit),None)
        if not row or not row.get(kind+'_url'):
            abort(404)
        try:
            content,name = pdf_source.read(row[kind+'_url'],record_key=unit+'/'+kind)
        except SharePointError as error:
            return jsonify(error=str(error)),error.status
        response=send_file(io.BytesIO(content),mimetype='application/pdf',download_name=name,
                           as_attachment=request.args.get('descargar')=='1',conditional=True,max_age=0)
        response.headers['Cache-Control']='no-store, private'
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    @app.get('/api/documentos-vehiculos')
    def vehicle_documents():
        url = os.getenv('HP_USERS_API_URL','').strip() or os.getenv('CONTROL_VEHICULAR_API_URL','').strip() or DEFAULT_URL
        token = os.getenv('HP_USERS_API_TOKEN','').strip() or os.getenv('CONTROL_VEHICULAR_API_TOKEN','').strip()
        data, metadata = source.get(url, token, force=request.args.get('actualizar') in {'inicial','1'}, refresh=True)
        if data is None:
            return jsonify(error=metadata['error'] or 'No se pudieron consultar los documentos.', _conexion=metadata), 503
        return jsonify(**data, _conexion=metadata)
