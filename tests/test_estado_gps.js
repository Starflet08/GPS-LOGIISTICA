/* Ejecutar desde la raíz: Get-Content tests/test_estado_gps.js -Raw | node */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync('templates/index.html', 'utf8');
const start = source.indexOf('function clasificarEstadoGPS(');
const end = source.indexOf('function iconoVehiculo(', start);
const classify = new Function(source.slice(start, end) + '; return clasificarEstadoGPS;')();

// Regresión: U-02 conserva 3 km/h de las 13:07:45 con ACC apagado;
// su comunicación de las 13:08:11 no debe convertir ese punto en movimiento.
const parked = classify({status: '1', speed: '3', accStatus: '0', gpsTime: '2026-10-21 19:07:45', hbTime: '2026-10-21 19:08:11'});
assert.equal(parked.key, 'parked');
assert.equal(parked.color, '#ec6262');
assert.equal(classify({status: '0', speed: '3', accStatus: '0'}).key, 'offline');
assert.equal(classify({status: '1', speed: '3', accStatus: '1'}).key, 'moving');
assert.equal(classify({status: '1', speed: '0', accStatus: '1'}).key, 'idle');
assert.equal(classify({status: '1', speed: null, accStatus: '0'}).key, 'parked');
assert.equal(classify({status: '1', speed: '3'}).key, 'pending');
assert.equal(classify({status: '1', speed: null, accStatus: '1'}).key, 'pending');
console.log('7 comprobaciones del estado GPS correctas, incluida la regresión de U-02.');
