# HP Logística — acceso general y navegación móvil

1. Copia el `.env` anterior (Tracksolid y Google Maps) a esta carpeta.
2. `pip install -r requirements.txt`
3. `python configurar_acceso.py` — crea un usuario general y contraseña; no hay credenciales predeterminadas. Conserva el resto del .env.
4. Opcional: define `CONTROL_VEHICULAR_API_URL` en .env con la URL /exec válida de Apps Script. Si no se define se conserva la anterior. El acceso a Google sigue sujeto a sus permisos; no se ha cambiado el origen JSONP.
5. `python app.py` y abre http://localhost:5000. Para HTTPS configura HP_COOKIE_SECURE=1 y usa una clave de sesión persistente (el configurador la genera).

El login de Flask protege páginas y endpoints; salir elimina la sesión. Control vehicular ya no tiene login de demostración. En pantallas hasta 900px, Panel y Mapa son vistas excluyentes; seleccionar una unidad abre el mapa. En escritorio se mantiene el diseño dividido. El selector de tema cambia la navegación y superficies principales del monitoreo; no es un tema oscuro integral del dashboard. Se mantiene el login externo del mapa original de Tracksolid si se utiliza ese proveedor.

Antes de producción: HTTPS, limitar intentos de login en el proxy, cuentas individuales/roles y revisión de autorización de comandos GPS; la cuenta general es una primera etapa. Apps Script sigue siendo una conexión externa y requiere permisos apropiados. No publicar datos privados por JSONP abierto.

Pruebas: cuatro suites JS originales pasaron; sintaxis Python y JS verificadas. Flask no instalado en el entorno de edición: pruebas Python y validación visual/dispositivos pendientes.

Login: se restaura el diseño original de Control Vehicular, con formulario POST real. Usa un correo electrónico como usuario al ejecutar configurar_acceso.py. Recordarme y recuperación de contraseña no están implementados y no se muestran.
