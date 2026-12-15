/* Consulta al entrar y una sola actualización cada 60 segundos o por clic. */
(function (root) {
    class ControlRefresh {
        constructor({load, hidden = () => document.hidden, clock = root, interval = 60000}) {
            this.load = load; this.hidden = hidden; this.clock = clock; this.interval = interval;
            this.timer = null; this.pending = null; this.started = false;
        }
        schedule() {
            if (this.timer !== null) this.clock.clearTimeout(this.timer);
            if (!this.started) return;
            this.timer = this.clock.setTimeout(() => {
                this.timer = null;
                this.schedule();
                if (!this.hidden()) this.run('auto');
            }, this.interval);
        }
        run(reason) {
            if (this.pending) return this.pending;
            this.schedule();
            this.pending = Promise.resolve().then(() => this.load(reason)).finally(() => { this.pending = null; });
            return this.pending;
        }
        start(hasSnapshot) {
            if (this.started) return;
            this.started = true;
            return this.run('initial');
        }
        refresh() { return this.run('manual'); }
        stop() {
            this.started = false;
            if (this.timer !== null) this.clock.clearTimeout(this.timer);
            this.timer = null;
        }
    }
    root.ControlRefresh = ControlRefresh;
})(typeof window === 'undefined' ? globalThis : window);
