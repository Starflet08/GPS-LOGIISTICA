const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let rows = [['Nombre','Correo','Contraseña','Rol'], ['Persona de prueba','test@example.com','scrypt:32768:8:1$salt$hash','dirección']];
let reads = 0, writes = 0, released = 0;
const sheet = {
    getLastRow: () => rows.length,
    getRange: (row, column, height, width) => ({
        getDisplayValues() { reads++; return rows.slice(row-1,row-1+height).map(r=>r.slice(column-1,column-1+width)); },
        clearContent() { rows[row-1]=['','','','']; },
        setValues(values) { writes++; values.forEach((r,i)=>{ rows[row-1+i] ||= []; r.forEach((v,j)=>rows[row-1+i][column-1+j]=v); }); }
    })
};
const context = {PropertiesService:{getScriptProperties:()=>({getProperty:()=> 'test-secret'})},
    SpreadsheetApp:{openById:()=>({getSheetByName:()=>sheet})},
    LockService:{getScriptLock:()=>({tryLock:()=>true,releaseLock:()=>released++})},
    ContentService:{MimeType:{JSON:'application/json'},createTextOutput:text=>({text,setMimeType(){return this;}})}};
vm.createContext(context);
vm.runInContext(fs.readFileSync('deploy/usuarios_apps_script.gs','utf8'),context);
function post(data) { return JSON.parse(context.doPost({postData:{contents:JSON.stringify(data)}}).text); }
assert.equal(post({accion:'usuarios_buscar',correo:'test@example.com',token:'incorrecto'}).codigo,'token_invalido');
assert.equal(reads,0,'Sin token no se lee la tabla');
const result=post({accion:'usuarios_buscar',correo:' TEST@example.com ',token:'test-secret'});
assert.equal(result.usuario.nombre,'Persona de prueba');
assert.equal(result.usuario.rol,'direccion');
assert.equal(result.usuario.contrasena_hash,'scrypt:32768:8:1$salt$hash');
assert.equal(post({accion:'usuarios_buscar',correo:'nadie@example.com',token:'test-secret'}).usuario,null);
rows.push([...rows[1]]);
assert.equal(post({accion:'usuarios_buscar',correo:'test@example.com',token:'test-secret'}).error,true,'Correos duplicados no autentican');
rows.pop();
const save={accion:'usuarios_guardar',nombre:'Persona de prueba',correo:'test@example.com',rol:'empleado',contrasena_hash:'pbkdf2:sha256:1000000$salt$hash',token:'test-secret'};
assert.equal(post({...save,contrasena_hash:'texto-plano'}).error,true);
assert.equal(writes,0,'No se guardan contraseñas en texto');
assert.equal(post({...save,rol:'superusuario'}).error,true);
assert.equal(post(save).ok,true);
assert.equal(rows.length,2,'Actualizar un correo no duplica la fila');
assert.equal(rows[1][3],'empleado');
assert.equal(released,1);
assert.equal(post({...save,crear_solo:true,nombre:'No sobrescribir'}).codigo,'correo_duplicado');
assert.equal(rows[1][0],'Persona de prueba');
assert.equal(writes,1,'Crear un correo existente no sobrescribe la cuenta');
assert.equal(post({...save,correo:'otro@example.com'}).ok,true);
assert.equal(rows.length,3);
console.log('Usuarios: acceso privado, identidad, roles, contraseñas protegidas y correos duplicados verificados.');

rows.push(['Admin','admin@example.com','pbkdf2:sha256:1000000$salt$hash','administrador']);
const actor='admin@example.com';
const list=post({accion:'usuarios_listar',token:'test-secret'});
assert.equal(list.usuarios.length,3);
assert(!JSON.stringify(list).includes('hash'));
const edit={accion:'usuarios_editar',token:'test-secret',actor,correo_original:'test@example.com',nombre:'Editada',correo:'editada@example.com',rol:'logistica'};
assert.equal(post({...edit,actor:'otro@example.com'}).codigo,'sin_permiso');
assert.equal(post({...edit,correo:'otro@example.com'}).codigo,'correo_duplicado');
const originalHash=rows[1][2];
assert.equal(post(edit).ok,true); assert.equal(rows[1][0],'Editada'); assert.equal(rows[1][2],originalHash); assert.equal(rows[1][3],'logistica');
assert.equal(post({...edit,correo_original:actor,correo:actor,rol:'empleado'}).codigo,'ultimo_administrador');
assert.equal(post({accion:'usuarios_eliminar',token:'test-secret',actor,correo_original:actor}).codigo,'cuenta_actual');
assert.equal(post({accion:'usuarios_eliminar',token:'test-secret',actor,correo_original:'editada@example.com'}).ok,true);
assert.equal(post({accion:'usuarios_buscar',token:'test-secret',correo:'editada@example.com'}).usuario,null);
assert.equal(post({...edit,correo_original:'missing@example.com'}).codigo,'usuario_no_encontrado');
console.log('Listado sin claves, edicion conserva clave, rol, duplicados, ultimo administrador y eliminacion: OK');

const newHash='pbkdf2:sha256:1000000$salt$'+'a'.repeat(64);
const reset={accion:'usuarios_password',token:'test-secret',actor,correo_original:'otro@example.com',contrasena_hash:newHash};
const before=[...rows[2]];
assert.equal(post({...reset,actor:'otro@example.com'}).codigo,'sin_permiso');
assert.equal(post({...reset,contrasena_hash:'texto-plano'}).codigo,'datos_invalidos');
assert.equal(post({...reset,correo_original:'missing@example.com'}).codigo,'usuario_no_encontrado');
assert.equal(post(reset).ok,true); assert.equal(rows[2][2],newHash);
assert.equal(rows[2][0],before[0]); assert.equal(rows[2][1],before[1]); assert.equal(rows[2][3],before[3]);
assert(!JSON.stringify(post({accion:'usuarios_listar',token:'test-secret'})).includes(newHash));
console.log('Cambio de contraseña: permisos, hash obligatorio y demás campos conservados: OK');

const fuelRows=[['UNIDAD_ID','ESTADO_UNIDAD','USUARIO','ID_VEHICULO','PROGRAMA','TANQUE_LLEGADA'],['U-01','Disponible','Nombre privado','Auto','Programa','1/2'],['U-06','Disponible','','Auto','','0']];
let fuelReads=0;
context.SpreadsheetApp.Dimension={ROWS:'ROWS'};
context.SpreadsheetApp.openById=()=>({getSheetByName:name=>name==='Datos modelados'?{
 getRange:(row)=>typeof row==='string'?{getDataRegion:()=>({getLastRow:()=>fuelRows.length})}:{getDisplayValues:()=>{fuelReads++;return fuelRows;}}
}:sheet});
assert.equal(post({accion:'combustible_leer',token:'incorrecto'}).codigo,'token_invalido');assert.equal(fuelReads,0);
const fuelResult=post({accion:'combustible_leer',token:'test-secret'});
assert.deepEqual(fuelResult.combustible,[['UNIDAD_ID','TANQUE_LLEGADA'],['U-01','1/2'],['U-06','0']]);
assert(!JSON.stringify(fuelResult).includes('Nombre privado'));
console.log('Combustible privado CE: token, unidad, cero real y campos mínimos verificados.');

const docsRows=[['U-01','','','','','','','001234','','','','card.pdf','','000567','','','','policy.pdf']];
const rich=url=>({getLinkUrl:()=>url,getRuns:()=>[{getLinkUrl:()=>url}]});
let docsReads=0;
context.SpreadsheetApp.openById=()=>({getSheetByName:name=>name==='CONTROL_DOCUMENTACION'?{
 getRange:(row,col)=>typeof row==='string'?{getDataRegion:()=>({getLastRow:()=>2})}:
 col===3?{getDisplayValues:()=>{docsReads++;return docsRows;}}:
 {getRichTextValues:()=>[[rich(col===14?'https://example.com/card.pdf':'https://example.com/policy.pdf')]]}
}:sheet});
assert.equal(post({accion:'documentos_leer',token:'incorrecto'}).codigo,'token_invalido');assert.equal(docsReads,0);
const documents=post({accion:'documentos_leer',token:'test-secret'}).documentos;
assert.deepEqual(documents,[{unidad:'U-01',tarjeta:'001234',tarjeta_url:'https://example.com/card.pdf',poliza:'000567',poliza_url:'https://example.com/policy.pdf'}]);
console.log('Documentos privados: token, columnas C/J/N/P/T, ceros iniciales y enlaces enriquecidos verificados.');
