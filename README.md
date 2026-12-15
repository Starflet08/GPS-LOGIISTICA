# GPS-LOGIISTICA · Logística HP

PWA de monitoreo GPS y control vehicular con Flask, Tracksolid, Google Maps y Google Sheets / Apps Script.

## Funciones

- Monitoreo GPS, mapa, recorridos y kilometraje.
- Google Calles y Tráfico; capas de mapas y vista adaptable a teléfonos y tablets.
- Control Vehicular con consulta nueva al entrar, animación de carga, actualización cada minuto y botón Actualizar.
- Configuración disponible desde todos los módulos: Flotas, Usuarios y Permisos por rol.
- Usuarios desde Google Sheets: alta, edición, roles, eliminación y cambio de contraseña exclusivo de administradores.
- Permisos de acceso por rol verificados en páginas y API, con almacenamiento persistente local.
- Contraseñas protegidas y revocación de sesiones al modificar los accesos.

## Instalación

Requiere Python 3.12 o compatible y acceso a las APIs utilizadas.

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

Copia `.env.example` a `.env` y configura Tracksolid, Google Maps, el secreto de sesión y Apps Script. No existe una contraseña predeterminada ni se incluye la configuración del servidor original.

## Google Sheets y primer administrador

1. En Apps Script configura las propiedades `ID_HOJA` (ID de tu archivo) y `CONTROL_VEHICULAR_API_TOKEN` (un token aleatorio privado).
2. Usa `deploy/control_vehicular_con_usuarios.gs` para una implementación nueva completa. Si ya tienes Control Vehicular, agrega `deploy/usuarios_apps_script.gs` conservando tus otras funciones.
3. Actualiza la implementación y configura su URL `/exec` y el mismo token en `.env`.
4. Crea la tabla y el primer administrador con los asistentes; las contraseñas se solicitan de forma oculta:

```sh
python deploy/administrar_usuarios.py preparar
python deploy/administrar_usuarios.py guardar --nombre Administrador --correo admin@example.com --rol administrador
python deploy/administrar_usuarios.py activar --correo admin@example.com
```

La pestaña **Usuarios** utiliza Nombre, Correo, Contraseña y Rol. La columna Contraseña contiene un hash, no la clave original. Los roles son administrador, logística, dirección y empleado. El token protege los datos privados; no lo publiques ni lo incluyas en URLs.

## Ejecutar

```sh
python app.py
```

Abre `http://localhost:5000`. Para instalar la PWA en otro dispositivo se requiere HTTPS confiable para ese dispositivo. En Windows se incluyen `deploy/configurar_https.ps1` e `iniciar_https.bat`; genera tus propios certificados y configura la IP de tu servidor. Para un despliegue público utiliza un servidor WSGI y HTTPS.

Las bases de Flotas, Permisos y sesiones se generan en `data/`. Respalda esa carpeta y `.env` de forma privada. No están incluidos en Git.

## Verificar y actualizar recursos

```sh
python -m unittest discover -s tests -p "test_*.py"
node tests/test_users_apps_script.js
python deploy/version_pwa.py
```

Node.js solo es necesario para ejecutar las pruebas JavaScript. Después de cambiar recursos de la PWA, actualiza su versión y recarga la aplicación.

## Contenido del repositorio

Incluye código, plantillas, recursos gráficos, pruebas y scripts de configuración. Excluye credenciales, certificados, bases de datos, sesiones, capturas del dashboard y datos operativos del servidor original. Las direcciones de Apps Script, el ID del archivo y las personalizaciones que usaban identificadores de GPS reales se configuran de nuevo en cada instalación.
