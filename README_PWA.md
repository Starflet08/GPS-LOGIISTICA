# Tracksolid GPS Control Center — PWA

## Instalación local
Conservar el `.env` original en la raíz (no se distribuye en este ZIP). La base SQLite original se conserva; tratar el ZIP como privado. Crear un entorno virtual nuevo y ejecutar `pip install -r requirements.txt`, luego `python app.py`. Abrir http://localhost:5000. No usar el servidor de desarrollo en producción.

## Producción
Usar un subdominio dedicado en la raíz `/`. Instalar gunicorn (`pip install gunicorn`) y ejecutar `gunicorn --workers 1 --threads 4 --bind 127.0.0.1:5000 app:app`. Configurar DNS, copiar deploy/nginx.conf a la configuración de Nginx, reemplazar gps.example.com, validar con `nginx -t`, recargar y ejecutar `certbot --nginx -d gps.example.com` (con Certbot instalado). Activar redirección HTTPS. No exponer el puerto 5000. Antes de exponer a Internet, configurar autenticación y autorización de usuarios, especialmente endpoints de comandos y flotas; el proyecto original no incorpora una protección integral. Restringir acceso mediante VPN o proxy autenticado mientras tanto. Restringir la clave Google Maps por dominio.

## Instalación móvil
Android: Chrome, abrir HTTPS, pulsar Instalar aplicación cuando aparezca o usar menú del navegador. iOS/iPadOS: Safari, Compartir, Agregar a pantalla de inicio, activar Abrir como app web si aparece. Escritorio: Chrome/Edge, menú de instalación. No requiere tiendas. El GPS en vivo y mapas externos requieren internet. No hay seguimiento continuo garantizado en segundo plano.

## HTTPS para pruebas desde el teléfono en la red local

Configurado el 14 de diciembre de 2026 para `https://IP_DEL_SERVIDOR:5443`.
El servidor HTTPS usa cookies de sesión seguras y un certificado firmado por
la autoridad local **HP Logistica PWA Local CA**. El puerto 5443 está permitido
solo en la interfaz Wi-Fi, desde la subred local. La computadora debe permanecer
encendida y el teléfono debe usar la misma red Wi-Fi.

1. Desde el teléfono, descargar el certificado público en
   `http://IP_DEL_SERVIDOR:5000/static/certs/hp-pwa-root.cer`.
2. Android: Ajustes > Seguridad y privacidad > Más ajustes de seguridad >
   Cifrado y credenciales > Instalar un certificado > Certificado de CA.
   Seleccionar el archivo descargado. Los nombres varían según el fabricante.
   [Instrucciones de Google](https://support.google.com/pixelphone/answer/2844832?hl=es).
3. iPhone: abrir el certificado en Safari e instalar el perfil desde Ajustes >
   General > VPN y gestión de dispositivos. Después, en General > Información >
   Ajustes de confianza de certificados, habilitar la confianza total para
   **HP Logistica PWA Local CA**.
   [Instrucciones de Apple](https://support.apple.com/es-es/102390).
4. Abrir `https://IP_DEL_SERVIDOR:5443`, comprobar que no aparece un error de
   certificado e iniciar sesión. Android: menú de Chrome > Instalar aplicación
   o Agregar a pantalla de inicio > Instalar. iPhone: Safari > Compartir >
   Agregar a pantalla de inicio.

Después de reiniciar la computadora, ejecutar `iniciar_https.bat`. La dirección
HTTP del puerto 5000 sirve para descargar el certificado antes de confiar en él.
El certificado público también se puede transferir al teléfono como archivo.
Las claves privadas permanecen en `data/https/`; solo el certificado público
se encuentra en `static/certs/`. No compartir ni publicar las claves privadas.

El certificado del servidor dura 365 días. Para renovarlo o si cambia la IP,
ejecutar en PowerShell `./deploy/configurar_https.ps1 -DireccionIP NUEVA_IP`
y reiniciar el servidor HTTPS. Se conserva la misma autoridad local, por lo
que no hace falta reinstalar el certificado de CA en el teléfono.

Verificado: conexión TLS con validación de la autoridad y de la IP, respuesta
200 en login, manifest, service worker, icono y certificado público; cookies
seguras y regla de firewall habilitada. Pendiente: instalar el certificado y
probar la instalación de la PWA en el teléfono físico.

## Conexión de Control Vehicular

El tablero consulta `/api/control-vehicular` con la sesión de la aplicación;
ya no ejecuta JSONP de Google en el navegador. El servidor conserva la última
lectura válida en `data/control-cache/` y la incluye en el HTML inicial. Abrir
el tablero no consulta Google. La actualización automática hace una petición
cada 60 segundos mientras la pestaña esté visible; Actualizar hace una petición
manual. No hay sondeo de seguimiento. Una revisión de contenido evita redibujar
el tablero cuando solo cambia la fecha. Los datos guardados mantienen su fecha.
Los errores de permisos se notifican sin
esperar 45 segundos; los reintentos automáticos tienen una pausa de 30 segundos.
El botón Actualizar permite reintentar inmediatamente. Chart.js 4.4.1 se sirve
localmente para evitar otra dependencia externa durante la carga.

Configurar `CONTROL_VEHICULAR_API_URL` y `CONTROL_VEHICULAR_API_TOKEN` en `.env`.
`deploy/control_vehicular_apps_script.gs` conserva los rangos originales y lee
una vez Datos modelados y una vez Reportes. Configurar el mismo token como
propiedad del proyecto. La alternativa privada `data/CONTROL_VEHICULAR_PEGAR.gs`
ya incluye el token y no requiere esa propiedad. No publicar este archivo ni
`data/CONFIGURAR_CONTROL_GOOGLE_PRIVADO.txt`.

Actualizar la implementación de Apps Script con una Nueva versión,
Ejecutar como Yo y acceso Cualquiera. El código valida el token antes de leer
la hoja; sin token no devuelve datos de la flotilla. El token no se envía al
navegador. La caché privada del servidor permanece fuera de `/static`.

Mientras la URL /exec solicite iniciar sesión, la API informa `permisos_google`.
La implementación de Google quedó conectada y devuelve las siete unidades.
Las pruebas locales cubren sesión, carga inicial, caché, intervalos, errores,
reintentos, token y lecturas de Apps Script.

## Diseño de la PWA

Se conserva el diseño general, los temas claro y oscuro y la navegación previa.
Solo Monitoreo GPS separa visualmente Panel y Mapa en móvil. La ficha GPS vuelve
al mapa; los controles de Recorridos, Tracksolid, Flotas, Configuración y las
capas mantienen su estructura y funciones anteriores. `static/gps-view.css`
limita el ajuste a la vista GPS. `static/pwa-design.css` y `static/hp-theme.js`
conservan el diseño compartido. No se añaden dependencias.

## Cambios
- app.py: rutas manifest y worker, no-store para páginas y API, debug desactivado.
- templates/index.html: metadatos, controles PWA, evento de actualización GPS, fetch sin caché.
- static/flotas.js: solicitudes sin caché HTTP.
- static/mobile.css: ajustes táctiles, áreas seguras, mapas, tarjetas, filtros, tablas y orientación.
- static/pwa.js: instalación, recuperación de conexión, actualización y resize de Leaflet.
- static/service-worker.js: lista cerrada de recursos estáticos; no almacena HTML dinámico, API ni mapas externos; fallback offline.
- static/manifest.json, offline.html, icons/: configuración, pantalla offline e iconos nuevos en guinda corporativo.
- deploy/: ejemplo Nginx y generador de versión. Ejecutar `python deploy/version_pwa.py` tras cambios antes de desplegar. Las versiones se activan cuando se cierran todas las ventanas antiguas, sin recargar a mitad de un comando.
- tests/test_pwa.py: pruebas de rutas y cabeceras.

## Validación
Pruebas Python de autenticación, PWA, flotas, recorridos y Control Vehicular;
pruebas JavaScript de transporte, frecuencia, Apps Script y GPS. Comprobado en
Chrome aislado: cero consultas al abrir con una lectura guardada, una consulta
al minuto y una consulta por clic. Capturas a 320, 390 y 1440 píxeles en temas
claro y oscuro, reportes y acceso; sin desbordamiento horizontal ni errores de
JavaScript en las vistas revisadas. Monitoreo visual usa una fuente vacía de
prueba para no consultar Tracksolid durante el diseño. La conexión de Control
Vehicular se verifica aparte con Google real. Sigue siendo recomendable revisar
el resultado en el teléfono físico, incluidos instalación, rotación y uso offline.

Configuración usa una tuerquita junto al tema. En Mapa GPS móvil solo se
muestran la cartografía y sus controles; las pestañas de módulos siguen en
Panel. El selector de capas se presenta como una hoja inferior en móvil y un
panel flotante en escritorio, sin cambiar sus proveedores ni sus funciones.

Actualización de comportamiento (14/12/2026): Control Vehicular consulta al
entrar al Panel y muestra los bloques animados de carga; después consulta cada
60 segundos y mediante Actualizar, sin solicitudes simultáneas. Si falla la
lectura inicial se recuperan los datos guardados. Google Calles usa Maps
JavaScript API y comparte instancia con Tráfico; se retiró Street View.
La ficha GPS móvil aparece abajo, con cierre de 44 px fijo y contenido
independiente desplazable. Tablets en horizontal desde 768 px usan lista y
mapa juntos; los teléfonos mantienen las vistas Panel/Mapa.

Carga rápida de Control Vehicular: la consulta inicial devuelve primero la
última lectura del servidor y luego el resultado nuevo por la misma conexión.
Cada entrada fuerza una consulta nueva a Google, aunque la lectura guardada
tenga menos de un minuto. La lectura guardada solo anticipa la presentación. No se añaden
sondeos. La animación de carga y el indicador Actualizando siguen activos;
los datos previos se identifican como guardados y conservan su fecha real.
La lectura completa de Google puede seguir tardando; ya no bloquea el tablero
cuando existe una lectura guardada. Sin datos guardados se espera la fuente.
