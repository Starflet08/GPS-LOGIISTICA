/* Capas flotantes de Recorridos, con el mismo diseño que Monitoreo. */
window.installRouteLayers = function(map, area) {
    const menu = document.createElement('details'); menu.className = 'map-layer-menu';
    menu.innerHTML = `<summary aria-label="Capas del recorrido"><span class="layer-preview preview-map">▱</span><span>Capas</span></summary><div class="map-layer-panel"><div class="map-layer-heading"><strong>Capas del mapa</strong><label><input type="checkbox" data-weather-toggle> Windy</label></div><div class="map-layer-tiles"></div><p class="map-base-status" role="status" hidden></p></div>`;
    area.append(menu);
    const tiles = menu.querySelector('.map-layer-tiles'), enabled = menu.querySelector('[data-weather-toggle]'), notice = menu.querySelector('.map-base-status');
    const definitions = [['map','Mapa','map'],['google','Google · Calles','google-streets'],['satellite','Satélite','satellite'],['wind','Viento','wind'],['rain','Lluvia','rain'],['clouds','Nubes','clouds'],['temp','Temperatura','temp'],['gust','Rachas','gust'],['pressure','Presión','pressure']];
    const symbols = ['▱','G','▧','≋','☂','☁','°C','↝','◎'];
    let streets, base = 'map', weather = 'wind', frame = null, weatherUrl = '', timer, googleLiveMode = null;
    map.eachLayer(layer => { if (layer instanceof L.TileLayer && !streets) streets = layer; });
    const satellite = L.tileLayer('https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {maxZoom:19,noWrap:true,attribution:'Imágenes © Esri, Maxar, Earthstar Geographics y la comunidad GIS'});
    function update() {
        tiles.querySelectorAll('button[data-layer]').forEach(button => button.setAttribute('aria-pressed', String(((!googleLiveMode && button.dataset.layer === base) || (googleLiveMode === 'streets' && button.dataset.layer === 'google')) || (enabled.checked && button.dataset.layer === weather))));
    }
    let googleFeatures;
    const google = window.installGoogleMapOverlay(map, document.createElement('div'), {opacity:100,
        onChange(active) { if (!active && base === 'google') { base = 'map'; update(); } },
        onStatus(text) { notice.hidden = false; notice.textContent = text; }
    });
    function positionWeather() {
        if (!frame) return;
        const size = map.getSize(); L.DomUtil.setPosition(frame, map.containerPointToLayerPoint([0,0]));
        frame.style.width = size.x + 'px'; frame.style.height = size.y + 'px';
    }
    function refreshWeather() {
        if (!frame) return;
        const c = map.getCenter();
        const url = 'https://embed.windy.com/embed.html?' + new URLSearchParams({type:'map',location:'coordinates',lat:c.lat.toFixed(6),lon:c.lng.toFixed(6),zoom:map.getZoom(),overlay:weather,product:'ecmwf',level:'surface',metricWind:'km/h',metricTemp:'°C',metricRain:'mm'});
        if (url !== weatherUrl) { weatherUrl = url; frame.src = url; }
        positionWeather();
    }
    function toggleWeather() {
        clearTimeout(timer);
        if (enabled.checked && !frame) {
            const pane = map.getPane('routeWeather') || map.createPane('routeWeather'); pane.style.zIndex = '350'; pane.style.pointerEvents = 'none';
            frame = L.DomUtil.create('iframe','windy-map-frame',pane); frame.title = 'Windy: clima sobre el recorrido'; frame.tabIndex = -1; frame.inert = true; frame.setAttribute('aria-hidden','true'); frame.style.opacity = '0.85';
        } else if (!enabled.checked && frame) { frame.remove(); frame = null; weatherUrl = ''; }
        refreshWeather(); update();
    }
    definitions.forEach(([key,label,preview],index) => {
        const button = document.createElement('button'); button.type = 'button'; button.dataset.layer = key;
        button.innerHTML = `<span class="layer-preview preview-${preview}">${symbols[index]}</span><span>${label}</span>`;
        button.onclick = () => {
            if (['map','google','satellite'].includes(key)) {
                googleFeatures?.disable(); google.disable();
                if (map.hasLayer(satellite)) map.removeLayer(satellite);
                if (streets && !map.hasLayer(streets)) streets.addTo(map);
                base = key; notice.hidden = true;
                enabled.checked = false; toggleWeather();
                if (key === 'satellite') { if (streets) map.removeLayer(streets); satellite.addTo(map); }
                if (key === 'google') google.enable();
            } else { weather = key; enabled.checked = true; toggleWeather(); }
            update();
        };
        tiles.append(button);
    });
    googleFeatures = window.installGoogleMapFeatures(map, tiles, notice, {
        onChange(mode) { googleLiveMode = mode; update(); },
        onEnable() {
            google.disable();
            if (map.hasLayer(satellite)) map.removeLayer(satellite);
            if (streets && !map.hasLayer(streets)) streets.addTo(map);
            base = 'map'; enabled.checked = false; toggleWeather(); menu.open = false;
        }
    });
    enabled.addEventListener('change',toggleWeather);
    map.on('move zoom resize',positionWeather);
    map.on('moveend zoomend resize',() => { clearTimeout(timer); timer = setTimeout(refreshWeather,650); });
    menu.addEventListener('keydown',event => { if (event.key === 'Escape') { menu.open = false; menu.querySelector('summary').focus(); } });
    window.installMapLayersUI?.(menu);
    update();
};
