/* Sondeo configurable: una sola consulta activa y pausa sin temporizadores. */
class MonitorPolling {
    constructor({fetch, seconds = 60, clock = globalThis, onError = () => {}}) {
        this.fetch = fetch; this.clock = clock; this.onError = onError;
        this.timer = null; this.pending = false; this.running = false;
        this.setInterval(seconds);
    }
    setInterval(seconds) {
        if (![0, 5, 10, 30, 60, 120].includes(seconds)) throw new RangeError('Intervalo no permitido');
        this.seconds = seconds;
        if (this.timer !== null) this.clock.clearTimeout(this.timer);
        this.timer = null;
        if (this.running && !this.pending && seconds) this.schedule(0);
    }
    schedule(delay) {
        if (this.running && this.seconds && !this.pending) this.timer = this.clock.setTimeout(() => this.tick(), delay);
    }
    async tick() {
        this.timer = null;
        if (!this.running || !this.seconds || this.pending) return;
        this.pending = true;
        try { await this.fetch(); }
        catch (error) { this.onError(error); }
        finally { this.pending = false; this.schedule(this.seconds * 1000); }
    }
    start() { if (!this.running) { this.running = true; this.schedule(this.seconds * 1000); } }
    stop() { this.running = false; if (this.timer !== null) this.clock.clearTimeout(this.timer); this.timer = null; }
}
if (typeof module !== 'undefined' && module.exports) module.exports = MonitorPolling;
