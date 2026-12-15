"""Fuente de Control Vehicular: conexión del servidor y última lectura válida."""
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from flask import Response, jsonify, request, stream_with_context

DEFAULT_URL = ""
CALLBACK = "hpControlDashboard"
TTL = 60
RETRY_SECONDS = 30


class SourceError(Exception):
    def __init__(self, message, code="fuente_no_disponible"):
        super().__init__(message)
        self.code = code


def fetch_dashboard(url, token=""):
    params = {"callback": CALLBACK}
    if token:
        params["token"] = token
    try:
        with requests.get(url, params=params, timeout=(4, 35), stream=True) as response:
            host = urlparse(response.url).hostname or ""
            content_type = response.headers.get("Content-Type", "").lower()
            if host == "accounts.google.com" or response.status_code in (401, 403):
                raise SourceError(
                    "Google está solicitando iniciar sesión. Revisa quién puede acceder "
                    "a la implementación de Apps Script y su URL /exec.", "permisos_google")
            response.raise_for_status()
            if "text/html" in content_type:
                raise SourceError(
                    "Apps Script devolvió una página de Google en lugar de los datos. "
                    "Revisa los permisos y la implementación /exec.", "permisos_google")
            chunks, total = [], 0
            for chunk in response.iter_content(65536):
                total += len(chunk)
                if total > 8 * 1024 * 1024:
                    raise SourceError("La respuesta de Control Vehicular es demasiado grande.")
                chunks.append(chunk)
            text = b"".join(chunks).decode("utf-8-sig").strip()
    except requests.RequestException as error:
        raise SourceError("No se pudo conectar con la fuente de Control Vehicular. Intenta actualizar de nuevo.") from error
    # JSONP se interpreta como JSON; nunca se ejecuta código recibido de Google.
    wrapped = re.fullmatch(r"(?:/\*.*?\*/\s*)?" + CALLBACK + r"\s*\((.*)\)\s*;?", text, re.S)
    try:
        data = json.loads(wrapped.group(1) if wrapped else text)
    except (ValueError, TypeError) as error:
        raise SourceError("Apps Script no devolvió un JSON válido. Revisa la implementación /exec.") from error
    if isinstance(data, dict) and data.get("error") and data.get("codigo") == "token_invalido":
        raise SourceError("El token privado de Apps Script no coincide con el del servidor. Revisa CONTROL_VEHICULAR_API_TOKEN en ambos lugares.", "token_invalido")
    if not isinstance(data, dict) or data.get("error"):
        raise SourceError("Apps Script reportó un error al consultar la hoja. Revisa su registro de ejecuciones.")
    if not isinstance(data.get("flotilla"), list) or any(not isinstance(row, list) for row in data["flotilla"]):
        raise SourceError("La respuesta de Apps Script no contiene una tabla flotilla válida.")
    return data


@dataclass
class Snapshot:
    data: dict | None = None
    fetched_at: float = 0
    requested_at: float = 0
    loading: bool = False
    error: str = ""
    error_code: str = ""
    retry_at: float = 0
    revision: str = ""
    disk_modified: int = 0
    done: threading.Event = field(default_factory=threading.Event)


class DashboardSource:
    def __init__(self, cache_dir, fetcher=fetch_dashboard, clock=time.time, table_key="flotilla"):
        self.cache_dir = Path(cache_dir)
        self.fetcher = fetcher
        self.clock = clock
        self.table_key = table_key
        self.lock = threading.RLock()
        self.entries = {}

    def _read_saved(self, key):
        try:
            path = self.cache_dir / (key + ".json")
            saved = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(saved["data"].get(self.table_key), list) and isinstance(saved["fetched_at"], (int, float)):
                return Snapshot(data=saved["data"], fetched_at=saved["fetched_at"],
                                requested_at=saved.get("requested_at", saved["fetched_at"]),
                                revision=self._revision(saved["data"]), disk_modified=path.stat().st_mtime_ns)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        return Snapshot()

    @staticmethod
    def _revision(data):
        content = {key: value for key, value in data.items() if key not in ("actualizado", "_conexion")}
        return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]

    def _entry(self, key):
        if key not in self.entries:
            self.entries[key] = self._read_saved(key)
        entry = self.entries[key]
        # HTTP y HTTPS comparten la última lectura sin duplicar la carga inicial.
        if not entry.loading:
            try:
                modified = (self.cache_dir / (key + ".json")).stat().st_mtime_ns
                if modified != entry.disk_modified:
                    saved = self._read_saved(key)
                    if saved.data is not None and saved.fetched_at > entry.fetched_at:
                        entry.data, entry.fetched_at, entry.revision = saved.data, saved.fetched_at, saved.revision
                        entry.requested_at = saved.requested_at
                        entry.error = entry.error_code = ""
                        entry.retry_at = 0
                    entry.disk_modified = modified
            except OSError:
                pass
        return entry

    def _snapshot(self, entry):
        age = max(0, self.clock() - entry.fetched_at) if entry.data is not None else None
        return entry.data, {
            "actualizando": entry.loading, "desactualizado": age is not None and (age >= TTL or bool(entry.error)),
            "antiguedad_segundos": round(age) if age is not None else None,
            "obtenido": datetime.fromtimestamp(entry.fetched_at, timezone.utc).isoformat() if entry.data is not None else None,
            "error": entry.error, "codigo": entry.error_code, "revision": entry.revision}

    def peek(self, url, token=""):
        """Lectura instantánea: nunca consulta Google ni inicia actualizaciones."""
        key = hashlib.sha256((url + "\0" + token).encode()).hexdigest()
        with self.lock:
            return self._snapshot(self._entry(key))

    def _refresh(self, key, entry, url, token):
        try:
            data = self.fetcher(url, token)
            fetched_at = self.clock()
            # Archivo privado del servidor; no se almacena en el navegador ni en /static.
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.cache_dir, delete=False) as saved:
                    json.dump({"data": data, "fetched_at": fetched_at, "requested_at": entry.requested_at}, saved, ensure_ascii=False)
                    temporary = Path(saved.name)
                temporary.replace(self.cache_dir / (key + ".json"))
            except OSError:
                # Una restricción de escritura no debe impedir mostrar los datos.
                if "temporary" in locals():
                    try:
                        temporary.unlink(missing_ok=True)
                    except OSError:
                        pass
            with self.lock:
                entry.data, entry.fetched_at = data, fetched_at
                entry.revision = self._revision(data)
                entry.error = entry.error_code = ""
                entry.retry_at = 0
        except Exception as error:
            with self.lock:
                entry.error = str(error) if isinstance(error, SourceError) else "No se pudo actualizar Control Vehicular."
                entry.error_code = getattr(error, "code", "fuente_no_disponible")
                entry.retry_at = self.clock() + RETRY_SECONDS
        finally:
            with self.lock:
                entry.loading = False
                entry.done.set()

    def get(self, url, token="", force=False, refresh=False, wait_seconds=40):
        key = hashlib.sha256((url + "\0" + token).encode()).hexdigest()
        with self.lock:
            entry = self._entry(key)
            now = self.clock()
            # Absorbe pequeñas variaciones de red del temporizador de 60 segundos.
            due = entry.data is None or force or (refresh and now - entry.requested_at >= TTL - 0.5)
            if not entry.loading and (force or now >= entry.retry_at) and due:
                entry.loading = True
                entry.requested_at = now
                entry.done.clear()
                threading.Thread(target=self._refresh, args=(key, entry, url, token), daemon=True).start()
            # Una petición por minuto o por clic; su respuesta trae el resultado final.
            # No hacen falta consultas de seguimiento cada pocos segundos.
            wait = entry.loading and (entry.data is None or force or refresh)
        if wait:
            entry.done.wait(wait_seconds)
        with self.lock:
            return self._snapshot(entry)


def register_control_vehicular(app):
    source = DashboardSource(Path(app.root_path) / "data" / "control-cache")
    app.extensions["control_vehicular_source"] = source

    @app.get("/api/control-vehicular")
    def control_vehicular_data():
        url = os.getenv("CONTROL_VEHICULAR_API_URL", "").strip() or DEFAULT_URL
        token = os.getenv("CONTROL_VEHICULAR_API_TOKEN", "").strip()
        action = request.args.get("actualizar")
        if action == "inicial":
            def progressive():
                saved, metadata = source.peek(url, token)
                # La primera lectura no espera la ejecución remota de Apps Script.
                if saved is not None:
                    yield json.dumps({**saved, "_conexion": {**metadata, "actualizando": True}}, ensure_ascii=False) + "\n"
                data, metadata = source.get(url, token, force=True)
                if data is None:
                    yield json.dumps({"error": metadata["error"] or "La fuente sigue preparando los datos.",
                                      "codigo": metadata["codigo"], "_conexion": metadata}) + "\n"
                else:
                    yield json.dumps({**data, "_conexion": metadata}, ensure_ascii=False) + "\n"
            return Response(stream_with_context(progressive()), mimetype="application/x-ndjson",
                            headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"})
        data, metadata = source.get(url, token, force=action == "1", refresh=action == "auto")
        if data is None:
            return jsonify(error=metadata["error"] or "La fuente sigue preparando los datos. Intenta actualizar de nuevo.",
                           codigo=metadata["codigo"], _conexion=metadata), 503 if metadata["actualizando"] else 502
        return jsonify(**{**data, "_conexion": metadata})
