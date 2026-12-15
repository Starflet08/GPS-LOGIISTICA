/* Panel y mapa separados únicamente en Monitoreo GPS móvil. */
(() => {
    const monitor = document.getElementById('vistaMonitor');
    const switcher = document.getElementById('hpViewSwitch');
    if (!monitor || !switcher) return;
    const mobile = matchMedia('(max-width:767px), (max-width:900px) and (orientation:portrait)');
    let frame;
    function resizeMap() {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => {
            if (typeof mapaMonitor !== 'undefined' && mapaMonitor) mapaMonitor.invalidateSize({pan:false});
        });
    }
    function sync() {
        const active = monitor.classList.contains('activa');
        switcher.hidden = !active;
        document.body.classList.toggle('hp-gps-map-view', active && mobile.matches && monitor.dataset.hpView === 'map');
        if (active && monitor.dataset.hpView === 'map') resizeMap();
    }
    function view(value) {
        monitor.dataset.hpView = value === 'map' ? 'map' : 'panel';
        switcher.querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.hpView === monitor.dataset.hpView)));
        sync();
    }
    switcher.querySelectorAll('button').forEach(button => button.addEventListener('click', () => view(button.dataset.hpView)));
    window.hpShowMonitorMap = () => { if (mobile.matches) view('map'); };
    new MutationObserver(sync).observe(monitor,{attributes:true,attributeFilter:['class']});
    mobile.addEventListener('change',sync);
    window.addEventListener('resize', () => { if (monitor.dataset.hpView === 'map') resizeMap(); });
    view('panel');
})();
