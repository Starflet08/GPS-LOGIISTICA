/* Desde la raíz: Get-Content tests/test_monitor_refresh.js -Raw | node */
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync('static/monitor-refresh.js', 'utf8');
const Polling = new Function(source + '; return MonitorPolling;')();
function fakeClock() {
    let id = 0;
    const tasks = new Map();
    return {tasks, setTimeout(fn, delay) { tasks.set(++id, {fn, delay}); return id; }, clearTimeout(id) { tasks.delete(id); }, fire() { const [key, task] = tasks.entries().next().value; tasks.delete(key); return task.fn(); }};
}
(async () => {
    const clock = fakeClock(); let calls = 0, release;
    const poll = new Polling({clock, seconds: 5, fetch: () => { calls++; return new Promise(resolve => release = resolve); }});
    poll.start(); poll.start();
    assert.equal(clock.tasks.size, 1);
    assert.equal([...clock.tasks.values()][0].delay, 5000);
    const pending = clock.fire();
    assert.equal(calls, 1);
    poll.setInterval(10);
    await poll.tick();
    assert.equal(calls, 1, 'No se permiten consultas superpuestas');
    assert.equal(clock.tasks.size, 0);
    release(); await pending;
    assert.equal([...clock.tasks.values()][0].delay, 10000);
    poll.setInterval(0);
    assert.equal(clock.tasks.size, 0);
    poll.setInterval(30);
    assert.equal([...clock.tasks.values()][0].delay, 0);
    const next = clock.fire();
    poll.setInterval(0);
    release(); await next;
    assert.equal(clock.tasks.size, 0, 'Pausar durante una consulta no debe reactivar el sondeo');
    poll.stop();
    const errors = [], otherClock = fakeClock();
    const failure = new Polling({clock: otherClock, seconds: 120, fetch: async () => { throw new Error('unavailable'); }, onError: error => errors.push(error.message)});
    failure.start(); await otherClock.fire();
    assert.deepEqual(errors, ['unavailable']);
    assert.equal([...otherClock.tasks.values()][0].delay, 120000);
    failure.stop(); assert.equal(otherClock.tasks.size, 0);
    assert.throws(() => failure.setInterval(1), RangeError);
    for (const seconds of [0, 5, 10, 30, 60, 120]) {
        const c = fakeClock(), p = new Polling({clock: c, seconds, fetch: async () => {}});
        p.start(); assert.equal(c.tasks.size, seconds ? 1 : 0); p.stop();
    }
    console.log('Sondeo verificado: intervalos, pausa, cambios durante consultas, recuperación y ausencia de solapamientos.');
})().catch(error => { console.error(error); process.exitCode = 1; });
