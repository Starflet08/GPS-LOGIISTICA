"""Último tanque registrado en CE; lectura privada compartida por GPS y Control."""
import os
import re
from pathlib import Path

import requests
from flask import jsonify, request
from control_vehicular import DashboardSource, SourceError, DEFAULT_URL


def normalize_fuel_table(table):
    if not isinstance(table, list) or not table or not isinstance(table[0], list):
        raise SourceError("Google no devolvió el bloque de combustible.")
    headers = [str(v).strip().upper() for v in table[0]]
    if 'UNIDAD_ID' not in headers or 'TANQUE_LLEGADA' not in headers:
        raise SourceError("Faltan UNIDAD_ID o TANQUE_LLEGADA en el bloque de combustible.")
    key, value = headers.index('UNIDAD_ID'), headers.index('TANQUE_LLEGADA')
    result, seen = [], set()
    for row in table[1:]:
        if not isinstance(row, list):
            raise SourceError("El bloque de combustible no tiene un formato válido.")
        unit = str(row[key] if len(row)>key else '').strip().upper()
        if not unit:
            continue
        match = re.fullmatch(r'U[\s-]*0*(\d+)', unit)
        if not match:
            continue
        unit = 'U-' + match[1].zfill(2)
        if unit in seen:
            raise SourceError("Hay unidades duplicadas en el bloque de combustible.")
        seen.add(unit)
        result.append({'unidad': unit, 'tanque': str(row[value] if len(row)>value and row[value] is not None else '').strip()})
    return result


def fetch_fuel(url, token):
    if not token or not url.startswith('https://script.google.com/macros/s/'):
        raise SourceError("Falta configurar la conexión privada de combustible.")
    try:
        response = requests.post(url, json={'accion':'combustible_leer','token':token}, timeout=(4,25))
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        raise SourceError("No se pudo actualizar el combustible desde Google.") from error
    if not isinstance(data, dict) or data.get('error'):
        raise SourceError("No se pudo leer TANQUE_LLEGADA. Revisa la conexión privada de Google.")
    return {'combustible':normalize_fuel_table(data.get('combustible')), 'actualizado':data.get('actualizado')}


def register_fuel_levels(app):
    source = DashboardSource(Path(app.root_path)/'data'/'fuel-cache', fetcher=fetch_fuel, table_key='combustible')
    app.extensions['fuel_source'] = source

    @app.get('/api/combustible')
    def fuel_levels():
        url = os.getenv('HP_USERS_API_URL','').strip() or os.getenv('CONTROL_VEHICULAR_API_URL','').strip() or DEFAULT_URL
        token = os.getenv('HP_USERS_API_TOKEN','').strip() or os.getenv('CONTROL_VEHICULAR_API_TOKEN','').strip()
        mode = request.args.get('actualizar')
        data, metadata = source.get(url, token, force=mode in {'inicial','1'}, refresh=True)
        if data is None:
            return jsonify(error=metadata['error'] or 'No se pudo consultar el combustible.', _conexion=metadata), 503
        return jsonify(**data, _conexion=metadata)
