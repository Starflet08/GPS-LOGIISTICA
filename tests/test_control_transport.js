const assert = require('node:assert/strict');
const fs = require('node:fs');
const html = fs.readFileSync('templates/control_vehicular.html','utf8');
const start = html.indexOf('async function cargarDatos(');
const end = html.indexOf('function llenarFiltroUnidades()',start);
const source = html.slice(start,end);
const create = new Function('fetch','AbortController','setTimeout','clearTimeout','aplicarRespuesta',
    'const API_URL="/api/control-vehicular";'+source+';return cargarDatos;');
(async () => {
    const applied = [], calls = [];
    const payload = {flotilla:[['UNIDAD_ID'],['U-01']],_conexion:{desactualizado:false,actualizando:false}};
    const load = create(async (url, options) => {
        calls.push({url,options}); return {ok:true,status:200,json:async () => payload};
    },AbortController,setTimeout,clearTimeout,(...args) => applied.push(args));
    await load();
    assert.equal(calls[0].url,'/api/control-vehicular?actualizar=inicial');
    assert.equal(calls[0].options.credentials,'same-origin');
    assert.equal(calls[0].options.cache,'no-store');
    assert.equal(applied[0][1],false);
    payload._conexion.actualizando = true;
    await load('manual');
    assert.equal(calls[1].url,'/api/control-vehicular?actualizar=1');
    assert.equal(applied[1][1],true,'Los datos anteriores no se presentan como recién actualizados');
    await load('auto');
    assert.equal(calls[2].url,'/api/control-vehicular?actualizar=auto');
    const streamApplied = []; let release, step = 0, streamedRequests = 0;
    const first = {...payload, _conexion:{actualizando:true}}, last = {...payload, _conexion:{actualizando:false}};
    const encoded = new TextEncoder().encode(JSON.stringify(first)+'\n'+JSON.stringify(last)+'\n');
    const boundary = new TextEncoder().encode(JSON.stringify(first)+'\n').length;
    const streamLoad = create(async () => {
        streamedRequests++;
        return {ok:true,status:200,headers:{get:() => 'application/x-ndjson'},body:{getReader:() => ({read:async () => {
            step++;
            if (step===1) return {value:encoded.slice(0,17),done:false};
            if (step===2) return {value:encoded.slice(17,boundary),done:false};
            if (step===3) {await new Promise(resolve=>release=resolve); return {value:encoded.slice(boundary),done:false};}
            return {done:true};
        }})}};
    },AbortController,setTimeout,clearTimeout,(...args) => streamApplied.push(args));
    const streaming = streamLoad();
    await new Promise(setImmediate);
    assert.equal(streamApplied.length,1,'Se muestra la lectura guardada antes de terminar Google');
    assert.equal(streamApplied[0][1],true,'Se identifica como guardada mientras se actualiza');
    release(); await streaming;
    assert.equal(streamApplied.length,2);
    assert.equal(streamApplied[1][1],false);
    assert.equal(streamedRequests,1,'Lectura previa y resultado nuevo llegan en la misma solicitud');
    const denied = create(async () => ({status:401}),AbortController,setTimeout,clearTimeout,() => {});
    await assert.rejects(denied(),/sesión terminó/);
    const permissions = create(async () => ({ok:false,status:502,json:async () => ({error:'Revisa permisos de Google'})}),
        AbortController,setTimeout,clearTimeout,() => {});
    await assert.rejects(permissions(),/Revisa permisos/);
    let abort;
    const timeout = create((url,options) => new Promise((resolve,reject) => options.signal.addEventListener('abort',() => {
        const error = new Error('timeout'); error.name = 'AbortError'; reject(error);
    })),AbortController,fn => {abort=fn;},() => {},() => {});
    const pending = timeout(); abort();
    await assert.rejects(pending,/tardó demasiado/);
    assert.ok(!html.includes('dashboardCallback_'),'El navegador ya no inyecta scripts de Google para obtener los datos');
    console.log('Dashboard: conexión local, sesión, errores, límite de espera y datos anteriores verificados.');
})().catch(error => {console.error(error);process.exitCode=1;});
