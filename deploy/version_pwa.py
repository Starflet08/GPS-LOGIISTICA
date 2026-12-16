from pathlib import Path
import hashlib, re, json
root=Path(__file__).resolve().parents[1]
s=root/'static'
files=sorted([p for p in s.iterdir() if p.suffix in ('.css','.js') and p.name!='service-worker.js']+[s/'offline.html',s/'manifest.json']+list((s/'icons').glob('*.png'))+list((s/'icons').glob('*.svg'))+list((s/'control'/'vendor').glob('*.js'))+list((s/'vendor'/'pdfjs').glob('*.js')))
h=hashlib.sha256()
for p in files+[root/'templates/index.html',root/'templates/control_vehicular.html',root/'templates/login.html',root/'templates/hp_nav.html',root/'templates/users.html',root/'templates/fleet_section.html',root/'templates/fleets.html',root/'templates/permissions.html',root/'templates/no_modules.html',root/'templates/document_viewer.html']: h.update(p.read_bytes())
p=s/'service-worker.js'; t=p.read_text(); t=re.sub(r"const CACHE = '[^']+';",f"const CACHE = 'tracksolid-pwa-{h.hexdigest()[:16]}';",t); t=re.sub(r'const ASSETS = .*?;', 'const ASSETS = '+json.dumps(['/'+p.relative_to(root).as_posix() for p in files])+';',t); p.write_text(t)
