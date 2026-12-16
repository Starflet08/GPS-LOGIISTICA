# Logística HP — PWA integrada

Monitoreo GPS en `/` y Control Vehicular en `/control-vehicular`. Ambos usan
la sesión de HP, el manifest y el service worker. El acceso HTTPS local está en
`https://IP_DEL_SERVIDOR:5443` y se inicia con `iniciar_https.bat`.

Control Vehicular conserva su conexión privada con Apps Script, el inicio con
los datos incluidos, una actualización automática cada minuto y el botón
Actualizar. El último resultado se guarda únicamente en el servidor.

En Monitoreo GPS móvil, Panel muestra la lista y Mapa muestra la cartografía.
El cambio es visual y se limita a `vistaMonitor`, mediante static/gps-view.css
y static/hp-navigation.js. Seleccionar una unidad abre su ficha original sobre
el mapa. No se trasladan ni se reorganizan los controles de otros módulos.
Recorridos, sus opciones de reproducción, Tracksolid y Flotas mantienen su
estructura anterior. Configuración se muestra como una tuerquita junto al tema,
con la misma acción de Flotas. En Mapa GPS móvil se ocultan el encabezado y la
navegación de módulos; vuelven al regresar a Panel. Las capas conservan sus
proveedores, botones y eventos, con presentación agrupada tipo Marine Track
mediante static/map-layers-ui.js y static/map-layers.css.

Se conserva el diseño general de la PWA, su identidad guinda y sus temas claro
y oscuro. Las mejoras de carga de Control Vehicular permanecen activas.
Tras modificar recursos, ejecutar `python deploy/version_pwa.py`. Los scripts
de navegación y capas llevan versión en la URL para evitar caché de una
estructura anterior. Recargar la PWA después de activar los cambios.

Verificado: 40 pruebas Python, JavaScript de GPS, capas y frecuencia; navegador
Chrome aislado a 320, 390 y 1440 píxeles, selección de unidad, ficha original,
Panel/Mapa solo en GPS, controles de Recorridos y navegación a Flotas. Las
pruebas visuales reutilizan lecturas GPS guardadas y no consultan repetidamente
al proveedor. Hay un respaldo del cambio previo en data/respaldo_antes_restauracion.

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

Actualización (15/12/2026): tablets en horizontal usan Panel y Mapa separados.
Panel distribuye las tarjetas por el ancho disponible; Mapa ocupa el alto libre,
sin la columna de escritorio. La ficha queda al costado con cierre fijo y los
controles del mapa permanecen visibles. El cambio de orientación conserva la
vista elegida y reajusta el mapa. Se mantiene la distribución de escritorio
en pantallas grandes con ratón.

Combustible (15/12/2026): el medidor de la ficha GPS y las tarjetas de Control
Vehicular leen TANQUE_LLEGADA (CE) por UNIDAD_ID (BZ), mediante la consulta
privada combustible_leer de Apps Script. Es el último tanque registrado,
no una medición en tiempo real del GPS. Se consulta al entrar y cada minuto,
y también con Actualizar en Control. Un cero indica vacío; los valores
ausentes o desconocidos se muestran como Sin dato. Solo se muestran medidores,
con divisiones en 1/4, 1/2, 3/4 y lleno. Los niveles usan esmeralda desde 75%,
azul desde 30%, ámbar desde 15%, rojo en reserva y gris sin lectura. El dial
tiene fondo transparente y el texto Combustible; se conserva la barra de servicio.

Documentos de unidades: CONTROL_DOCUMENTACION vincula el económico (C) con
la tarjeta de circulación (J, enlace enriquecido N) y póliza (P, enlace T).
La consulta privada documentos_leer conserva los enlaces originales; los números
abren una ventana modal en la misma página con vista previa y cierre por botón,
Escape o fondo. Microsoft Graph obtiene el PDF con Sites.Selected y lectura
del sitio; el servidor se autentica con data/sharepoint/app.crt y app.key mediante
una aserción PS256. La llave y los tokens permanecen privados en el servidor.
Los PDF solo se sirven a sesiones con acceso a GPS o Control, sin caché de navegador
ni de la PWA, y se visualizan con PDF.js 6.5.438 alojado en la aplicación. El botón
Descargar PDF obtiene el mismo archivo sin abrir SharePoint. Se muestran
en la flotilla, las tarjetas de actividad y la ficha GPS. No se copian archivos ni
se modifican permisos de los documentos. Se actualiza al entrar, cada minuto y
mediante Actualizar. Los textos de actividad respetan los colores del tema.
