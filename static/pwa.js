(() => {
    const banner = document.getElementById('pwaConnection');
    const install = document.getElementById('installPWA');
    const help = document.getElementById('pwaInstallHelp');
    const standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    let promptEvent, recovering = false;
    function status(message) { banner.textContent = message; banner.hidden = !message; }
    function offline() { monitorPolling.stop(); status('Sin conexión. Las posiciones visibles pueden estar desactualizadas.'); }
    async function recover() {
        if (recovering || !navigator.onLine) return;
        recovering = true;
        status('Reconectando. Verificando posiciones GPS…');
        try { await probarAPI(); await cargarDispositivos(); await cargarUbicaciones(); }
        catch (_) { status('No se pudo actualizar GPS. Los datos visibles pueden estar desactualizados.'); }
        finally { recovering = false; if (navigator.onLine) monitorPolling.start(); else offline(); }
    }
    addEventListener('offline', offline);
    addEventListener('online', recover);
    addEventListener('gps-data-fresh', () => { if (navigator.onLine) status(''); });
    if (!navigator.onLine) offline();
    document.addEventListener('visibilitychange', () => { if (!document.hidden && navigator.onLine && intervaloMonitorSegundos) recover(); });
    if (!standalone && ios) install.hidden = false;
    addEventListener('beforeinstallprompt', e => { e.preventDefault(); promptEvent = e; if (!standalone) install.hidden = false; });
    install.addEventListener('click', async () => {
        if (promptEvent) { const e = promptEvent; promptEvent = null; install.hidden = true; await e.prompt(); await e.userChoice; }
        else if (ios) help.hidden = false;
    });
    document.getElementById('pwaHelpClose').onclick = () => { help.hidden = true; };
    addEventListener('appinstalled', () => { install.hidden = true; help.hidden = true; });
    if ('serviceWorker' in navigator && isSecureContext) {
        navigator.serviceWorker.register('/service-worker.js', {updateViaCache:'none'}).then(reg => {
            const check = () => { if (navigator.onLine) reg.update().catch(console.warn); };
            document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
            addEventListener('online', check);
            setInterval(check, 3600000);
        }).catch(console.error);
        // New versions activate automatically once all old app windows close.
    }
    let timer;
    addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => { if (mapaMonitor) mapaMonitor.invalidateSize(); if (mapaRuta) mapaRuta.invalidateSize(); }, 150); });
})();
