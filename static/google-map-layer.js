/* Calles y tráfico usan la misma instancia de Maps JavaScript API por mapa. */
const googleMapControllers = new WeakMap();
window.installGoogleMapOverlay = function (map) {
    return {
        enable: () => googleMapControllers.get(map)?.enable('streets'),
        disable: () => { const api = googleMapControllers.get(map); if (api?.getMode() === 'streets') api.disable(); }
    };
};

/* Una sola carga de la API para Monitoreo y Recorridos. */
let googleMapsApiPromise;
window.loadGoogleMapsApi = function () {
    if (googleMapsApiPromise) return googleMapsApiPromise;
    if (window.google?.maps?.TrafficLayer) return Promise.resolve(window.google.maps);
    googleMapsApiPromise = new Promise((resolve, reject) => {
        const key = JSON.parse(document.getElementById('googleMapsConfig')?.textContent || '""');
        if (!key) { reject(new Error('Falta configurar la clave de Google Maps.')); return; }
        const script = document.createElement('script');
        const timer = setTimeout(() => fail('Google Maps no respondió. Intenta de nuevo.'), 30000);
        function fail(message) { clearTimeout(timer); script.remove(); reject(new Error(message)); }
        window.hpGoogleMapsReady = () => { clearTimeout(timer); resolve(window.google.maps); };
        window.gm_authFailure = () => {
            fail('Google rechazó la clave. Revisa Maps JavaScript API, facturación y sitios permitidos.');
            document.dispatchEvent(new Event('googlemapsautherror'));
        };
        script.src = 'https://maps.googleapis.com/maps/api/js?' + new URLSearchParams({key, callback:'hpGoogleMapsReady', loading:'async', v:'weekly', language:'es', region:'MX'});
        script.async = true;
        script.onerror = () => fail('No se pudo conectar con Google Maps.');
        document.head.append(script);
    }).catch(error => { googleMapsApiPromise = null; throw error; });
    return googleMapsApiPromise;
};

window.installGoogleMapFeatures = function (map, tiles, notice, options = {}) {
    let mode = null, revision = 0, canvas, googleMap, traffic;
    const buttons = {};
    function status(text) { notice.textContent = text; notice.hidden = !text; }
    function update() {
        for (const key of Object.keys(buttons)) buttons[key].setAttribute('aria-pressed', String(mode === key));
        options.onChange?.(mode);
    }
    function sync() {
        if (!canvas || !googleMap || !mode) return;
        const size = map.getSize(), center = map.getCenter();
        L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
        canvas.style.width = size.x + 'px'; canvas.style.height = size.y + 'px';
        google.maps.event.trigger(googleMap, 'resize');
        googleMap.moveCamera({center:{lat:center.lat, lng:center.lng}, zoom:map.getZoom()});
    }
    function disable() {
        mode = null; revision++;
        traffic?.setMap(null);
        if (canvas) canvas.hidden = true;
        update(); status('');
    }
    async function enable(next) {
        if (mode === next) { disable(); return; }
        options.onEnable?.();
        disable(); mode = next; const request = ++revision; update();
        status('Cargando Google Maps…');
        try {
            const maps = await window.loadGoogleMapsApi();
            if (request !== revision || mode !== next) return;
            if (!googleMap) {
                const pane = map.getPane('googleLive') || map.createPane('googleLive');
                pane.style.zIndex = '310'; pane.style.pointerEvents = 'none';
                canvas = L.DomUtil.create('div', 'google-live-map', pane);
                googleMap = new maps.Map(canvas, {center:map.getCenter(), zoom:map.getZoom(), disableDefaultUI:true, clickableIcons:false, gestureHandling:'none', keyboardShortcuts:false, renderingType:'RASTER', mapTypeId:'roadmap', streetViewControl:false});
                traffic = new maps.TrafficLayer({autoRefresh:true});
            }
            canvas.hidden = false; sync();
            traffic.setMap(next === 'traffic' ? googleMap : null);
            status(next === 'traffic' ? 'Tráfico de Google · se actualiza automáticamente.' : 'Calles de Google Maps.');
        } catch (error) {
            if (request !== revision) return;
            disable(); status(error.message);
        }
    }
    for (const [key, label, symbol] of [['traffic','Tráfico Google','≋']]) {
        const button = document.createElement('button'); button.type = 'button';
        button.innerHTML = `<span class="layer-preview preview-google-${key}">${symbol}</span><span>${label}</span>`;
        button.addEventListener('click', () => enable(key)); tiles.append(button); buttons[key] = button;
    }
    map.on('move zoom resize', sync);
    map.on('unload', () => { disable(); canvas?.remove(); document.removeEventListener('googlemapsautherror', authError); });
    function authError() { if (mode) { disable(); status('Google rechazó la clave. Revisa Maps JavaScript API, facturación y sitios permitidos.'); } }
    document.addEventListener('googlemapsautherror', authError);
    update();
    const controller = {disable, enable, getMode: () => mode};
    googleMapControllers.set(map, controller);
    return controller;
};

document.dispatchEvent(new Event("googleoverlayready"));
