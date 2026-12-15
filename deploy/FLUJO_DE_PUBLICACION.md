# Publicación de cambios de Logística HP

Por instrucción del propietario, los cambios de esta aplicación deben verificarse
y publicarse tanto en `Starflet08/GPS-LOGIISTICA` como en el servidor
`85.31.233.62`, para que lleguen a la PWA.

1. Editar y verificar el proyecto original.
2. Regenerar los recursos de la PWA con `python deploy/version_pwa.py`.
3. Preparar la copia pública en `.publish/GPS-LOGIISTICA`, excluyendo credenciales,
   datos, certificados y conexiones privadas. Preservar la configuración real
   únicamente en el proyecto original y en el servidor.
4. Revisar y subir el commit a `main` sin sobrescribir trabajo ajeno.
5. Crear un ZIP de los archivos de ejecución modificados y enviarlo por el canal
   limitado de despliegue. La llave privada se guarda fuera de Git, en
   `data/server-access/hp-logistica-updates`.
6. Comprobar HTTPS, recursos, login y los módulos afectados en
   `https://85.31.233.62:5443`. Registrar el commit y la versión desplegada.

El canal de despliegue usa el usuario `hp-logistica-deploy` y un comando fijo.
No permite terminal, acceso a `.env`, bases de datos, certificados, configuración
de Nginx ni servicios distintos de Logística HP. Guarda una copia de los archivos
anteriores y restaura esos archivos si la aplicación falla al arrancar.

Cambios de infraestructura o dependencias nuevas pueden necesitar acceso
administrativo adicional. No volver a utilizar una llave temporal de root que ya
haya sido retirada.
