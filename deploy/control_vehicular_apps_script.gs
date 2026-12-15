/* Reemplaza el código de Apps Script por este archivo.
 * En Configuración del proyecto > Propiedades de la secuencia de comandos,
 * agrega CONTROL_VEHICULAR_API_TOKEN con el valor configurado en el servidor.
 * Implementación web: Ejecutar como yo; acceso Cualquiera.
 * Sin el token privado nunca se devuelven los datos de la hoja.
 */
function doGet(e) {
  const esperado = PropertiesService.getScriptProperties().getProperty("CONTROL_VEHICULAR_API_TOKEN");
  const recibido = e && e.parameter && e.parameter.token;
  if (!esperado || !recibido || recibido !== esperado) {
    return responderControl({error: true, codigo: "token_invalido", mensaje: "Acceso no autorizado."}, e);
  }

  const cache = CacheService.getScriptCache();
  const clave = "control-vehicular-v3";
  const guardado = cache.get(clave);
  if (guardado) return responderControl(JSON.parse(guardado), e);

  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) {
    return responderControl({error: true, mensaje: "La hoja se está actualizando. Intenta de nuevo."}, e);
  }
  try {
    const reciente = cache.get(clave);
    if (reciente) return responderControl(JSON.parse(reciente), e);
    const libro = SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty("ID_HOJA"));
    const hoja = libro.getSheetByName("Datos modelados");
    if (!hoja) return responderControl({error: true, mensaje: "No existe la hoja Datos modelados."}, e);
    const filas = hoja.getLastRow();
    // Una lectura de A:CD; las columnas y los bloques originales se conservan.
    const matriz = filas ? hoja.getRange(1, 1, filas, indiceColumna("CD") + 1).getDisplayValues() : [];
    const bloques = {
      alertas: ["A", "I"], simGps: ["K", "S"], tarjetas: ["V", "Z"],
      mantenimiento: ["AB", "AH"], cargas: ["AJ", "AL"], cargasResumen: ["AN", "AP"],
      kpis: ["AR", "AY"], flotilla: ["BA", "BO"], estados: ["BZ", "CD"]
    };
    const respuesta = {};
    Object.keys(bloques).forEach(function(nombre) {
      const columnas = bloques[nombre];
      respuesta[nombre] = obtenerBloqueMatriz(matriz, columnas[0], columnas[1]);
    });
    const reportes = libro.getSheetByName("Reportes");
    respuesta.reportes = reportes ? obtenerBloquesReporte(reportes) : {};
    respuesta.actualizado = new Date().toISOString();
    const json = JSON.stringify(respuesta);
    // CacheService admite hasta 100 KB por entrada. Este límite también cubre Unicode.
    if (json.length < 24000) cache.put(clave, json, 45);
    return responderControl(respuesta, e);
  } catch (error) {
    console.error(error);
    return responderControl({error: true, mensaje: "No se pudo leer la hoja de Control Vehicular."}, e);
  } finally {
    lock.releaseLock();
  }
}

function indiceColumna(letras) {
  return letras.split("").reduce(function(valor, letra) {
    return valor * 26 + letra.charCodeAt(0) - 64;
  }, 0) - 1;
}

function obtenerBloqueMatriz(matriz, columnaInicial, columnaFinal) {
  const inicio = indiceColumna(columnaInicial);
  const fin = indiceColumna(columnaFinal) + 1;
  let ultima = matriz.length;
  while (ultima && !String(matriz[ultima - 1][inicio] || "").trim()) ultima--;
  return matriz.slice(0, ultima).map(function(fila) { return fila.slice(inicio, fin); });
}

function obtenerBloquesReporte(hoja) {
  const filas = hoja.getLastRow(), columnas = hoja.getLastColumn();
  if (!filas || !columnas) return {};
  const matriz = hoja.getRange(1, 1, filas, columnas).getDisplayValues();
  const inicios = [];
  matriz[0].forEach(function(valor, indice) {
    const nombre = String(valor || "").trim();
    if (nombre) inicios.push({nombre: nombre, columna: indice});
  });
  const bloques = {};
  inicios.forEach(function(bloque, indice) {
    const fin = inicios[indice + 1] ? inicios[indice + 1].columna : columnas;
    let clave = bloque.nombre, contador = 2;
    while (Object.prototype.hasOwnProperty.call(bloques, clave)) clave = bloque.nombre + "_" + contador++;
    bloques[clave] = matriz.map(function(fila) { return fila.slice(bloque.columna, fin); });
  });
  return bloques;
}

function responderControl(datos, e) {
  const json = JSON.stringify(datos);
  const callback = e && e.parameter && e.parameter.callback;
  if (callback && /^[A-Za-z_$][0-9A-Za-z_$]*$/.test(callback)) {
    return ContentService.createTextOutput(callback + "(" + json + ");").setMimeType(ContentService.MimeType.JAVASCRIPT);
  }
  return ContentService.createTextOutput(json).setMimeType(ContentService.MimeType.JSON);
}
