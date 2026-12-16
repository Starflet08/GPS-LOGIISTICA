"""Copia pública revisable: conserva datos y credenciales solo en el proyecto privado."""
import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.publish' / 'GPS-LOGIISTICA'


def main():
    if not (OUT / '.git').exists():
        raise SystemExit('Primero clona el repositorio en .publish/GPS-LOGIISTICA.')
    if subprocess.check_output(['git','-C',str(OUT),'status','--porcelain']):
        raise SystemExit('La copia pública tiene cambios pendientes; revísalos antes de preparar otra publicación.')
    files = list(ROOT.glob('*.py')) + list(ROOT.glob('*.md')) + list(ROOT.glob('*.txt')) + list(ROOT.glob('*.bat')) + [ROOT/'.env.example']
    for folder in ['static','templates','deploy','tests','imagenes_unidades']:
        files.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and 'certs' not in p.parts)
    private_ids = set()
    for path in files:
        target = OUT / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        if path.suffix == '.gs':
            text = target.read_text(encoding='utf-8')
            patterns = [r'(const ID_HOJA\s*=\s*)"([^"]+)"', r'(SpreadsheetApp\.openById\()"([^"]+)"']
            for pattern in patterns:
                private_ids.update(match[1] for match in re.findall(pattern,text))
                text = re.sub(pattern, lambda m: m[1]+'PropertiesService.getScriptProperties().getProperty("ID_HOJA")',text)
            target.write_text(text,encoding='utf-8')
    path = OUT/'control_vehicular.py'
    path.write_text(re.sub(r'^DEFAULT_URL = .*$', 'DEFAULT_URL = ""', path.read_text(encoding='utf-8'), flags=re.M),encoding='utf-8')
    path = OUT/'sharepoint_pdf.py'
    if path.exists():
        path.write_text(re.sub(r'^DEPLOYMENT = .*$', 'DEPLOYMENT = {}', path.read_text(encoding='utf-8'), flags=re.M),encoding='utf-8')
    path = OUT/'templates/index.html'
    text = path.read_text(encoding='utf-8')
    text = re.sub(r'(function estiloMarcadorUnidad\(gps\)\s*\{\s*const catalogo = )\{.*?\n    \};',r'\1{}; // Personaliza los estilos con tu configuración privada.',text,flags=re.S)
    path.write_text(text,encoding='utf-8')
    path = OUT/'static/markers/LEEME.txt'
    path.write_text(re.sub(r'(?<!\d)\d{15}(?!\d)','IMEI_DE_TU_VEHICULO',path.read_text(encoding='utf-8')),encoding='utf-8')
    for path in OUT.glob('*.md'):
        path.write_text(path.read_text(encoding='utf-8').replace('192.168.1.159','IP_DEL_SERVIDOR'),encoding='utf-8')
    path=OUT/'deploy/configurar_https.ps1'
    path.write_text(path.read_text(encoding='utf-8').replace("'192.168.1.159'","'127.0.0.1'"),encoding='utf-8')
    for name in ['templates/index.html','tests/test_recorridos.py']:
        path=OUT/name
        path.write_text('\n'.join(line.rstrip() for line in path.read_text(encoding='utf-8').rstrip().splitlines())+'\n',encoding='utf-8')
    values = dotenv_values(ROOT/'.env')
    secrets = [v for k,v in values.items() if v and len(v)>=12 and k not in {'LOCAL_TZ','TRACKSOLID_API_URL','HP_REVOKED_USERS','HP_LOGIN_USER'}]
    module=ast.parse((ROOT/'control_vehicular.py').read_text(encoding='utf-8-sig'))
    for node in module.body:
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='DEFAULT_URL' for t in node.targets):
            value=ast.literal_eval(node.value)
            if value:secrets.append(value)
    secrets.extend(private_ids)
    findings=[]
    names=subprocess.check_output(['git','-C',str(OUT),'ls-files','--cached','--others','--exclude-standard','-z']).decode().split('\0')
    for name in filter(None,names):
        path=OUT/name
        if name.startswith('data/') and name!='data/.gitkeep':
            findings.append(name);continue
        if path.suffix.lower() in {'.png','.jpg','.jpeg','.webp','.ico'}:continue
        text=path.read_text(encoding='utf-8')
        if any(value in text for value in secrets) or re.search(r'AIza[\w-]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',text):
            findings.append(name)
    if findings:
        raise SystemExit('Revisa datos privados en: '+', '.join(sorted(set(findings))))
    subprocess.run([sys.executable,str(OUT/'deploy/version_pwa.py')],check=True)
    print('Copia pública preparada y revisada; no se ha hecho commit ni push.')


if __name__=='__main__':main()
