# Logística HP en el servidor

- Aplicación: https://85.31.233.62:5443
- Proyecto: `/opt/hp-logistica`
- Servicio: `hp-logistica.service`, habilitado para arrancar automáticamente.
- Proceso interno: Gunicorn en `127.0.0.1:8050`, accesible solo desde el servidor.
- Proxy: sitio Nginx `/etc/nginx/sites-available/hp-logistica`.
- Configuración privada: `/opt/hp-logistica/.env`.
- Flotas, permisos y revocaciones de sesiones: `/opt/hp-logistica/data/`.

La aplicación usa una cookie propia (`hp_logistica_session`) para coexistir con
los otros servicios de la misma IP. La dirección principal en el puerto 443
conserva la aplicación que ya estaba instalada.

## Operación por SSH

```sh
sudo systemctl status hp-logistica
sudo journalctl -u hp-logistica -n 100 --no-pager
sudo systemctl restart hp-logistica
sudo nginx -t
```

No requiere dejar una terminal abierta ni mantener encendida la computadora local.

## HTTPS

Utiliza el certificado válido existente para la IP en
`/etc/keplerlink/acme/live/keplerlink-ip/`. Su renovación está programada en
`keplerlink-ip-renew.timer`, que recarga Nginx al renovarlo. Conservar esa renovación
es necesario para las aplicaciones que comparten el certificado de esta IP.

## Actualizaciones y respaldos

Antes de actualizar, respalda de forma privada `.env` y las bases de `data/`.
La instalación conserva las personalizaciones de vehículos del proyecto original;
la copia pública de GitHub no contiene esos identificadores ni la configuración
privada. Las dependencias instaladas se registraron en
`/opt/hp-logistica/deploy/linux/requirements-lock.txt`.

Después de cambiar plantillas o recursos:

```sh
cd /opt/hp-logistica
.venv/bin/python deploy/version_pwa.py
sudo systemctl restart hp-logistica
```

La llave SSH utilizada para el despliegue fue temporal y se retira al finalizar.
