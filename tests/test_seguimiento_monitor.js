/* Desde la raíz: Get-Content tests/test_seguimiento_monitor.js -Raw | node */
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync('templates/index.html', 'utf8');
const start = source.indexOf('function seguirUnidadSeleccionada()');
const end = source.indexOf('async function seleccionarGPS(', start);
const context = {card: {hidden: false}, active: true, selected: {imei: '123'}, points: [{imei: '123', lat: 18, lng: -92}]};
let center = {lat: 19, lng: -93}, zoom = 16, calls = 0;
const map = {getSize: () => ({x: 900, y: 600}), getCenter: () => center, panTo: ([lat,lng]) => { center = {lat,lng}; calls++; }};
const document = {getElementById: id => id === 'unitMapCard' ? context.card : {classList: {contains: () => context.active}}};
function follow() { return new Function('mapaMonitor','dispositivoSeleccionado','ubicaciones','document',source.slice(start,end) + '; return seguirUnidadSeleccionada();')(map,context.selected,context.points,document); }
assert.equal(follow(), true); assert.deepEqual(center, {lat: 18, lng: -92});
context.points[0].lat = 18.1; follow(); assert.equal(center.lat, 18.1); assert.equal(zoom, 16);
const previous = calls; follow(); assert.equal(calls, previous, 'No recentrar si ya está centrado');
center = {lat: 20, lng: -95}; follow(); assert.equal(center.lat, 18.1, 'Recuperar seguimiento tras mover manualmente el mapa');
context.card.hidden = true; assert.equal(follow(), false);
context.card.hidden = false; context.active = false; assert.equal(follow(), false);
context.active = true;
for (const invalid of [{lat:0,lng:0},{lat:NaN,lng:-92},{lat:91,lng:-92},{lat:null,lng:null}]) {
    context.points = [{imei:'123',...invalid}]; assert.equal(follow(),false);
}
context.points = [{imei:'456',lat:18,lng:-92}]; assert.equal(follow(),false);
context.selected = null; assert.equal(follow(),false);
console.log('Seguimiento verificado: nuevas posiciones, zoom conservado, cierre, cambio de pestaña y GPS inválido.');
