/* Ejecutar desde la raíz: Get-Content tests/test_google_map_features.js -Raw | node */
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
class Element {
    constructor() { this.children = []; this.style = {}; this.attrs = {}; this.handlers = {}; this.classList = {toggle(){}}; }
    append(...items) { this.children.push(...items); }
    setAttribute(k,v) { this.attrs[k] = v; }
    addEventListener(k,fn) { this.handlers[k] = fn; }
    querySelector() { return this.children[0]; }
    focus() {}
    remove() { this.removed = true; }
    click() { return this.handlers.click?.(); }
}
const document = {createElement:() => new Element(), dispatchEvent(){}, addEventListener(){}, removeEventListener(){}};
const context = {document, window:{}, Event:class {}, setTimeout, clearTimeout, URLSearchParams,
    L:{DomUtil:{create:() => new Element(),setPosition(){}}, DomEvent:{disableClickPropagation(){},disableScrollPropagation(){}}}};
vm.createContext(context);
vm.runInContext(fs.readFileSync('static/google-map-layer.js','utf8'),context);
let mapsCreated = 0;
class Layer { setMap(map) { this.map = map; } }
class Panorama { setVisible(value) { this.visible = value; } setPano(pano) { this.pano = pano; } }
let resolvePanorama;
const maps = {Map:class { constructor() { mapsCreated++; } moveCamera(camera) { this.camera = camera; } },
    TrafficLayer:Layer, StreetViewCoverageLayer:Layer, StreetViewService:class {getPanorama() { return new Promise(resolve => resolvePanorama = resolve); }},
    StreetViewPanorama:Panorama, StreetViewPreference:{NEAREST:'nearest'}, event:{trigger(){}}};
context.google = {maps};
const handlers = {}, container = new Element(), tiles = new Element(), notice = new Element();
const map = {getContainer:() => container, getPane(){},createPane:() => new Element(),
    getSize:() => ({x:800,y:600}), getCenter:() => ({lat:20,lng:-100}),getZoom:() => 12,
    containerPointToLayerPoint:x => x, on:(name,fn) => { handlers[name] = fn; }};
const features = context.window.installGoogleMapFeatures(map, tiles, notice);
(async () => {
    let release;
    context.window.loadGoogleMapsApi = () => new Promise(resolve => release = resolve);
    const trafficButton = tiles.children[0];
    assert.equal(tiles.children.length,1,'Solo se agrega tráfico, sin Street View');
    trafficButton.click(); features.disable(); release(maps);
    await new Promise(setImmediate);
    assert.equal(mapsCreated,0,'Una carga tardía no debe reactivar la capa');
    context.window.loadGoogleMapsApi = async () => maps;
    const streets = context.window.installGoogleMapOverlay(map);
    await streets.enable();
    assert.equal(features.getMode(),'streets');
    assert.equal(mapsCreated,1);
    assert.match(notice.textContent,/Calles/);
    trafficButton.click(); await new Promise(setImmediate);
    assert.equal(trafficButton.attrs['aria-pressed'],'true');
    assert.match(notice.textContent,/automáticamente/);
    await streets.enable();
    assert.equal(trafficButton.attrs['aria-pressed'],'false');
    assert.equal(mapsCreated,1,'Calles y tráfico reutilizan la misma instancia de API');
    streets.disable();
    assert.equal(features.getMode(),null);
    features.disable();
    context.window.loadGoogleMapsApi = async () => { throw new Error('Clave rechazada'); };
    trafficButton.click(); await new Promise(setImmediate);
    assert.equal(trafficButton.attrs['aria-pressed'],'false');
    assert.equal(notice.textContent,'Clave rechazada');
    console.log('Google Maps: tráfico, cambio de capas, calles mediante API, cargas tardías y errores verificados.');
})().catch(error => { console.error(error); process.exitCode = 1; });
