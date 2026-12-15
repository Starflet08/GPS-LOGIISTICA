const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('deploy/control_vehicular_apps_script.gs', 'utf8');
const rows = Array.from({length:8}, () => Array(82).fill(''));
rows[0][0] = 'ALERTA'; rows[5][0] = 'Seguro';
rows[0][52] = 'UNIDAD_ID'; rows[1][52] = 'U-01'; rows[1][53] = 'Disponible';
rows[0][77] = 'UNIDAD_ID'; rows[1][77] = 'U-01'; rows[1][81] = 'Programa de prueba';
const reports = [['Combustible','','Combustible',''],['U-01','100','U-02','200']];
let dataReads = 0, reportReads = 0, opens = 0, cached = null, released = 0;
const makeSheet = (data, read) => ({getLastRow:() => data.length, getLastColumn:() => data[0].length,
    getRange:() => ({getDisplayValues:() => {read(); return data;}})});
const context = {console, Date, PropertiesService:{getScriptProperties:() => ({getProperty:() => 'private-test-token'})},
    CacheService:{getScriptCache:() => ({get:() => cached, put:(key,value) => cached = value})},
    LockService:{getScriptLock:() => ({tryLock:() => true,releaseLock:() => released++})},
    SpreadsheetApp:{openById:() => {opens++; return {getSheetByName:name => name === 'Datos modelados'
        ? makeSheet(rows, () => dataReads++) : makeSheet(reports, () => reportReads++)};}},
    ContentService:{MimeType:{JSON:'json',JAVASCRIPT:'javascript'},createTextOutput:text => ({text,setMimeType(type){this.type=type;return this;}})}};
vm.createContext(context); vm.runInContext(source,context);
assert.equal(JSON.parse(context.doGet({parameter:{}}).text).error, true);
assert.equal(opens,0,'Sin token no se consulta ni se devuelve la hoja');
const result = context.doGet({parameter:{token:'private-test-token'}});
const data = JSON.parse(result.text);
assert.equal(data.flotilla.length,2);
assert.equal(data.flotilla[1][0],'U-01');
assert.equal(data.estados[1][4],'Programa de prueba');
assert.equal(data.alertas.length,6,'Cada bloque conserva su propia última fila');
assert.deepEqual(data.reportes.Combustible,[['Combustible',''],['U-01','100']]);
assert.deepEqual(data.reportes.Combustible_2,[['Combustible',''],['U-02','200']]);
assert.equal(dataReads,1); assert.equal(reportReads,1); assert.equal(released,1);
const second = context.doGet({parameter:{token:'private-test-token',callback:'hpControlDashboard'}});
assert.ok(second.text.startsWith('hpControlDashboard('));
assert.equal(dataReads,1,'La segunda visita reutiliza los datos válidos');
assert.equal(opens,1);
assert.equal(JSON.parse(context.doGet({parameter:{token:'bad'}}).text).error,true);
console.log('Apps Script: acceso privado, una lectura por hoja, rangos originales, reportes y caché verificados.');
