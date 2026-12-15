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

/* Añadir al proyecto de Control Vehicular. No modifica doGet ni los reportes.
 * CONTROL_VEHICULAR_API_TOKEN debe existir en las propiedades del proyecto.
 * La tabla Usuarios nunca se devuelve desde doGet ni con JSONP.
 */
function doPost(e) {
  let solicitud;
  try { solicitud = JSON.parse(e.postData.contents); }
  catch (_) { return respuestaUsuarios_({error:true, codigo:"solicitud_invalida"}); }
  const secreto = PropertiesService.getScriptProperties().getProperty("CONTROL_VEHICULAR_API_TOKEN");
  if (!secreto || solicitud.token !== secreto) {
    return respuestaUsuarios_({error:true, codigo:"token_invalido"});
  }
  try {
    if (solicitud.accion === "usuarios_preparar") return respuestaUsuarios_(prepararUsuarios_());
    if (solicitud.accion === "documentos_leer") return respuestaUsuarios_(leerDocumentosVehiculos_());
    if (solicitud.accion === "combustible_leer") return respuestaUsuarios_(leerCombustiblePrivado_());
    if (solicitud.accion === "usuarios_buscar") return respuestaUsuarios_(buscarUsuario_(solicitud.correo));
    if (solicitud.accion === "usuarios_password") return respuestaUsuarios_(cambiarPasswordUsuario_(solicitud));
    if (solicitud.accion === "usuarios_listar") return respuestaUsuarios_(listarUsuarios_());
    if (solicitud.accion === "usuarios_editar" || solicitud.accion === "usuarios_eliminar") return respuestaUsuarios_(modificarUsuario_(solicitud));
    if (solicitud.accion === "usuarios_guardar") return respuestaUsuarios_(guardarUsuario_(solicitud));
    return respuestaUsuarios_({error:true, codigo:"accion_invalida"});
  } catch (_) {
    return respuestaUsuarios_({error:true, codigo:"usuarios_no_disponibles"});
  }
}

function respuestaUsuarios_(datos) {
  return ContentService.createTextOutput(JSON.stringify(datos)).setMimeType(ContentService.MimeType.JSON);
}

function hojaUsuarios_(crear) {
  const libro = SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty("ID_HOJA"));
  let hoja = libro.getSheetByName("Usuarios");
  if (!hoja && crear) hoja = libro.insertSheet("Usuarios");
  if (!hoja) throw new Error("Falta Usuarios");
  if (crear && hoja.getLastRow() === 0) hoja.getRange(1,1,1,4).setValues([["Nombre","Correo","Contraseña","Rol"]]);
  const encabezados = hoja.getRange(1,1,1,4).getDisplayValues()[0].map(normalizarUsuario_);
  if (encabezados.join("|") !== "nombre|correo|contrasena|rol") throw new Error("Encabezados inválidos");
  return hoja;
}

function normalizarUsuario_(valor) {
  return String(valor || "").trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

function prepararUsuarios_() {
  const hoja = hojaUsuarios_(true);
  hoja.setFrozenRows(1);
  hoja.getRange(1,1,1,4).setFontWeight("bold").setBackground("#eeeeee");
  hoja.setColumnWidth(1,220); hoja.setColumnWidth(2,280);
  hoja.setColumnWidth(3,240); hoja.setColumnWidth(4,170);
  hoja.getRange("C1").setNote("Contraseña protegida: contiene un hash, nunca la contraseña original. Usar administrar_usuarios.py para crear o cambiar accesos.");
  const regla = SpreadsheetApp.newDataValidation().requireValueInList(["administrador","logistica","dirección","empleado"], true).setAllowInvalid(false).build();
  const filas = Math.min(hoja.getMaxRows(),1000);
  if (filas > 1) hoja.getRange(2,4,filas-1,1).setDataValidation(regla);
  return {ok:true, hoja:"Usuarios", encabezados:["Nombre","Correo","Contraseña","Rol"]};
}

function filasUsuarios_(hoja, correo) {
  const filas = hoja.getLastRow();
  if (filas < 2) return [];
  return hoja.getRange(2,1,filas-1,4).getDisplayValues().map(function(fila, indice) {
    return {fila:fila, numero:indice+2};
  }).filter(function(item) { return String(item.fila[1]).trim().toLowerCase() === correo; });
}

function buscarUsuario_(correo) {
  correo = String(correo || "").trim().toLowerCase();
  if (!correo || correo.length > 254) return {usuario:null};
  const coincidencias = filasUsuarios_(hojaUsuarios_(false), correo);
  if (coincidencias.length > 1) throw new Error("Correo duplicado");
  if (!coincidencias.length) return {usuario:null};
  const fila = coincidencias[0].fila;
  return {usuario:{nombre:String(fila[0]).trim(), correo:correo, contrasena_hash:fila[2], rol:normalizarUsuario_(fila[3])}};
}

function guardarUsuario_(datos) {
  const nombre = String(datos.nombre || "").trim();
  const correo = String(datos.correo || "").trim().toLowerCase();
  const hash = String(datos.contrasena_hash || "");
  const rol = normalizarUsuario_(datos.rol);
  if (!nombre || nombre[0] === "=" || !/^[^\s@=]+@[^\s@]+\.[^\s@]+$/.test(correo) ||
      !/^(scrypt:|pbkdf2:sha256:)/.test(hash) || ["administrador","logistica","direccion","empleado"].indexOf(rol) === -1) {
    throw new Error("Datos inválidos");
  }
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) throw new Error("Escritura ocupada");
  try {
    const hoja = hojaUsuarios_(false);
    const coincidencias = filasUsuarios_(hoja, correo);
    if (coincidencias.length > 1) throw new Error("Correo duplicado");
    if (datos.crear_solo && coincidencias.length) return {error:true,codigo:"correo_duplicado"};
    const numero = coincidencias.length ? coincidencias[0].numero : hoja.getLastRow()+1;
    hoja.getRange(numero,1,1,4).setValues([[nombre,correo,hash,rol === "direccion" ? "dirección" : rol]]);
    return {ok:true, nombre:nombre, correo:correo, rol:rol};
  } finally { lock.releaseLock(); }
}

function listarUsuarios_() {
  const hoja=hojaUsuarios_(false), n=hoja.getLastRow();
  const filas=n<2?[]:hoja.getRange(2,1,n-1,4).getDisplayValues();
  return {usuarios:filas.filter(f=>String(f[1]).trim()).map(f=>({nombre:String(f[0]).trim(),correo:String(f[1]).trim().toLowerCase(),rol:normalizarUsuario_(f[3])}))};
}
function modificarUsuario_(datos) {
  const original=String(datos.correo_original||'').trim().toLowerCase(), actor=String(datos.actor||'').trim().toLowerCase();
  const eliminar=datos.accion==='usuarios_eliminar', nombre=String(datos.nombre||'').trim(), correo=String(datos.correo||'').trim().toLowerCase(), rol=normalizarUsuario_(datos.rol);
  if (!original || (!eliminar && (!nombre || nombre.length>100 || nombre[0]==='=' || correo.length>254 || !/^[^\s@=]+@[^\s@]+\.[^\s@]+$/.test(correo) || ['administrador','logistica','direccion','empleado'].indexOf(rol)===-1))) return {error:true,codigo:'datos_invalidos'};
  const lock=LockService.getScriptLock(); if(!lock.tryLock(5000)) throw new Error('Escritura ocupada');
  try {
    const hoja=hojaUsuarios_(false), autores=filasUsuarios_(hoja,actor), matches=filasUsuarios_(hoja,original);
    if(autores.length!==1 || normalizarUsuario_(autores[0].fila[3])!=='administrador') return {error:true,codigo:'sin_permiso'};
    if(matches.length!==1) return {error:true,codigo:'usuario_no_encontrado'};
    if(eliminar && original===actor) return {error:true,codigo:'cuenta_actual'};
    const actual=matches[0];
    if(normalizarUsuario_(actual.fila[3])==='administrador' && (eliminar || rol!=='administrador') && listarUsuarios_().usuarios.filter(u=>u.rol==='administrador').length<=1) return {error:true,codigo:'ultimo_administrador'};
    if(eliminar) hoja.getRange(actual.numero,1,1,4).clearContent();
    else {
      if(filasUsuarios_(hoja,correo).some(item=>item.numero!==actual.numero)) return {error:true,codigo:'correo_duplicado'};
      hoja.getRange(actual.numero,1,1,4).setValues([[nombre,correo,actual.fila[2],rol==='direccion'?'dirección':rol]]);
    }
    return {ok:true};
  } finally {lock.releaseLock();}
}

function cambiarPasswordUsuario_(datos) {
  const correo=String(datos.correo_original||'').trim().toLowerCase(), actor=String(datos.actor||'').trim().toLowerCase(), hash=String(datos.contrasena_hash||'');
  if(!correo || correo.length>254 || !/^pbkdf2:sha256:1000000\$[^$]+\$[a-f0-9]{64}$/.test(hash)) return {error:true,codigo:'datos_invalidos'};
  const lock=LockService.getScriptLock(); if(!lock.tryLock(5000)) throw new Error('Escritura ocupada');
  try {
    const hoja=hojaUsuarios_(false), autores=filasUsuarios_(hoja,actor), matches=filasUsuarios_(hoja,correo);
    if(autores.length!==1 || normalizarUsuario_(autores[0].fila[3])!=='administrador') return {error:true,codigo:'sin_permiso'};
    if(matches.length!==1) return {error:true,codigo:'usuario_no_encontrado'};
    hoja.getRange(matches[0].numero,3,1,1).setValues([[hash]]);
    return {ok:true};
  } finally {lock.releaseLock();}
}

function leerCombustiblePrivado_() {
  const hoja=SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty("ID_HOJA")).getSheetByName("Datos modelados");
  if(!hoja) throw new Error("Falta Datos modelados");
  const ultima=hoja.getRange("BZ1").getDataRegion(SpreadsheetApp.Dimension.ROWS).getLastRow();
  const filas=hoja.getRange(1,78,ultima,6).getDisplayValues();
  return {combustible:filas.map(function(fila){return [fila[0],fila[5]];}),actualizado:new Date().toISOString()};
}

function leerDocumentosVehiculos_() {
  const hoja=SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty("ID_HOJA")).getSheetByName("CONTROL_DOCUMENTACION");
  if(!hoja) throw new Error("Falta CONTROL_DOCUMENTACION");
  const ultima=hoja.getRange("C1").getDataRegion(SpreadsheetApp.Dimension.ROWS).getLastRow();
  if(ultima<2) return {documentos:[],actualizado:new Date().toISOString()};
  const filas=hoja.getRange(2,3,ultima-1,18).getDisplayValues();
  const tarjetas=hoja.getRange(2,14,ultima-1,1).getRichTextValues();
  const polizas=hoja.getRange(2,20,ultima-1,1).getRichTextValues();
  function enlace(celda,valor) {
    const links=celda ? [celda.getLinkUrl()].concat(celda.getRuns().map(function(run){return run.getLinkUrl();})) : [];
    if(/^https:[/][/]/i.test(String(valor||'').trim())) links.push(String(valor).trim());
    const unicos=links.filter(function(link,index,all){return link && /^https:[/][/]/i.test(link) && all.indexOf(link)===index;});
    return unicos.length===1 ? unicos[0] : '';
  }
  return {documentos:filas.filter(function(f){return String(f[0]||'').trim();}).map(function(f){
    const i=filas.indexOf(f);
    return {unidad:f[0],tarjeta:f[7],tarjeta_url:enlace(tarjetas[i][0],f[11]),poliza:f[13],poliza_url:enlace(polizas[i][0],f[17])};
  }),actualizado:new Date().toISOString()};
}
