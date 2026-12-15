const assert = require('node:assert/strict');
const fs = require('node:fs');
new Function(fs.readFileSync('static/control-refresh.js','utf8'))();
function fakeClock() {
    let id=0; const tasks=new Map();
    return {tasks,setTimeout(fn,delay){tasks.set(++id,{fn,delay});return id;},clearTimeout(key){tasks.delete(key);},
        tick(){const [key,task]=tasks.entries().next().value;tasks.delete(key);return task.fn();}};
}
const settle = () => new Promise(setImmediate);
(async () => {
    const calls=[],clock=fakeClock(); let hidden=false;
    const refresh=new ControlRefresh({clock,hidden:() => hidden,load:async reason => calls.push(reason)});
    refresh.start(true); refresh.start(true); await settle();
    assert.deepEqual(calls,['initial'],'Al abrir se realiza una sola consulta aun con lectura guardada');
    assert.equal(clock.tasks.size,1);
    assert.equal([...clock.tasks.values()][0].delay,60000);
    clock.tick(); await settle();
    assert.deepEqual(calls,['initial','auto']);
    assert.equal(clock.tasks.size,1,'Solo hay un temporizador, sin seguimiento cada 2.5 segundos');
    assert.equal([...clock.tasks.values()][0].delay,60000);
    await refresh.refresh();
    assert.deepEqual(calls,['initial','auto','manual']);
    assert.equal(clock.tasks.size,1);
    hidden=true; clock.tick(); await settle();
    assert.equal(calls.length,3,'Las pestañas ocultas no consultan la fuente');
    assert.equal(clock.tasks.size,1);
    refresh.stop(); assert.equal(clock.tasks.size,0);
    const coldClock=fakeClock(),coldCalls=[];
    const cold=new ControlRefresh({clock:coldClock,hidden:() => false,load:async reason => coldCalls.push(reason)});
    await cold.start(false);
    assert.deepEqual(coldCalls,['initial'],'Sin ninguna lectura previa solo se hace una consulta inicial');
    cold.stop();
    let release, requests=0;
    const busyClock=fakeClock(),busy=new ControlRefresh({clock:busyClock,hidden:() => false,load:() => {
        requests++; return new Promise(resolve => release=resolve);
    }});
    busy.start(true);
    const first=busy.refresh(),second=busy.refresh();
    assert.equal(first,second,'Dos clics no crean consultas simultáneas');
    await settle(); busyClock.tick(); await settle();
    assert.equal(requests,1); assert.equal(busyClock.tasks.size,1);
    release(); await first; busy.stop();
    console.log('Actualización: consulta al entrar, un minuto, botón manual, pestaña oculta y ausencia de consultas duplicadas verificados.');
})().catch(error => {console.error(error);process.exitCode=1;});
