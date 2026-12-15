from pathlib import Path
from getpass import getpass
from werkzeug.security import generate_password_hash
import secrets
p=Path(__file__).with_name('.env')
user=input('Usuario general: ').strip()
pw=getpass('Contraseña (mínimo 12 caracteres): ')
if not user or len(pw)<12: raise SystemExit('Usuario o contraseña inválidos')
if pw!=getpass('Confirmar contraseña: '): raise SystemExit('No coinciden')
from dotenv import set_key
p.touch(exist_ok=True)
for k,v in {'HP_LOGIN_USER':user,'HP_LOGIN_PASSWORD_HASH':generate_password_hash(pw),'HP_SESSION_SECRET':secrets.token_hex(32)}.items(): set_key(str(p),k,v)
print('Acceso configurado.')
