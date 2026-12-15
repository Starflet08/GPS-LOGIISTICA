#!/usr/bin/python3
"""Entrada fija para una llave de publicación; no ofrece terminal ni ejecuta scripts recibidos."""
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path, PurePosixPath

APP = Path('/opt/hp-logistica')
LIMIT = 64 * 1024 * 1024


def permitted(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '\\' in name or any(p.startswith('.') or p == '__pycache__' for p in path.parts):
        return False
    if len(path.parts) == 1:
        return bool(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*\.py', name))
    if path.parts[0] == 'templates':
        return path.suffix == '.html'
    if path.parts[0] == 'static' and 'certs' not in path.parts:
        return path.suffix.lower() in {'.js','.css','.html','.json','.svg','.png','.jpg','.jpeg','.webp','.ico','.woff','.woff2','.txt'}
    return False


def status():
    state = subprocess.check_output(['/usr/bin/systemctl','is-active','hp-logistica'], text=True).strip()
    return {'service': 'hp-logistica', 'status': state}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.hp-update-' + uuid.uuid4().hex)
    try:
        with temporary.open('xb') as output:
            output.write(content)
        temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    raw = sys.stdin.buffer.read(LIMIT + 1)
    if not raw:
        print(json.dumps(status()))
        return
    if len(raw) > LIMIT:
        raise ValueError('Paquete demasiado grande')
    archive = zipfile.ZipFile(io.BytesIO(raw))
    entries = archive.infolist()
    if not entries or len(entries) > 500 or sum(e.file_size for e in entries) > LIMIT:
        raise ValueError('Paquete fuera de los límites permitidos')
    updates = {}
    for entry in entries:
        if entry.is_dir() or not permitted(entry.filename) or (entry.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError('Ruta no permitida')
        if entry.filename in updates:
            raise ValueError('Ruta duplicada')
        path = APP / entry.filename
        if not path.resolve().is_relative_to(APP.resolve()):
            raise ValueError('Ruta fuera de la aplicación')
        content = archive.read(entry)
        if path.suffix == '.py':
            compile(content, entry.filename, 'exec')
        updates[entry.filename] = content
    backup_dir = Path('/var/backups/hp-logistica/releases')
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    release = time.strftime('%Y%m%d-%H%M%S', time.gmtime()) + '-' + uuid.uuid4().hex[:8]
    old = {name: (APP / name).read_bytes() if (APP / name).is_file() else None for name in updates}
    backup = backup_dir / (release + '.zip')
    with zipfile.ZipFile(backup, 'x', zipfile.ZIP_DEFLATED) as output:
        for name, content in old.items():
            if content is not None:
                output.writestr(name, content)
    backup.chmod(0o600)
    changed = []
    try:
        for name, content in updates.items():
            write(APP / name, content)
            changed.append(name)
        subprocess.run(['/usr/bin/systemctl','restart','hp-logistica'], check=True, timeout=45)
        for attempt in range(10):
            try:
                with urllib.request.urlopen('http://127.0.0.1:8050/login', timeout=5) as response:
                    if response.status == 200:
                        break
            except OSError:
                if attempt == 9:
                    raise RuntimeError('La aplicación no respondió tras actualizar')
                time.sleep(1)
        print(json.dumps({**status(), 'release': release, 'updated_files': len(updates)}))
    except BaseException:
        for name in changed:
            if old[name] is None:
                (APP / name).unlink(missing_ok=True)
            else:
                write(APP / name, old[name])
        subprocess.run(['/usr/bin/systemctl','restart','hp-logistica'], timeout=45)
        raise


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('No se aplicó la actualización: ' + type(error).__name__, file=sys.stderr)
        sys.exit(1)
