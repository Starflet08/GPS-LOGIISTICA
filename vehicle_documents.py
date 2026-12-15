"""Documentos por unidad, obtenidos mediante la conexión privada de Google."""
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import requests
from flask import jsonify, request
from control_vehicular import DashboardSource, SourceError, DEFAULT_URL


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

    @app.get('/api/documentos-vehiculos')
    def vehicle_documents():
        url = os.getenv('HP_USERS_API_URL','').strip() or os.getenv('CONTROL_VEHICULAR_API_URL','').strip() or DEFAULT_URL
        token = os.getenv('HP_USERS_API_TOKEN','').strip() or os.getenv('CONTROL_VEHICULAR_API_TOKEN','').strip()
        data, metadata = source.get(url, token, force=request.args.get('actualizar') in {'inicial','1'}, refresh=True)
        if data is None:
            return jsonify(error=metadata['error'] or 'No se pudieron consultar los documentos.', _conexion=metadata), 503
        return jsonify(**data, _conexion=metadata)
