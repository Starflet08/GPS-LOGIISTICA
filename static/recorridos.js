/* Consulta y reproducción del historial entregado por Tracksolid. */
(() => {
    "use strict";
    const $ = id => document.getElementById(id);
    const state = {points: [], trips: [], index: 0, clock: 0, playing: false, raf: 0, layers: [], request: null, generation: 0};
    let trafficReady = false;
    const localDate = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    const timeOf = value => parseTracksolidUTC(value)?.getTime() ?? NaN;
    const duration = ms => {
        const minutes = Math.floor(Math.max(0, ms) / 60000);
        return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
    };
    const posText = p => `${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}`;
    function status(text, error = false) { $("recStatus").textContent = text; $("recStatus").classList.toggle("error", error); }
    function populateVehicles() {
        const selected = $("recVehicle").value;
        $("recVehicle").replaceChildren();
        const vehicles = window.vehiclesForFleet ? window.vehiclesForFleet(dispositivos, $("recFleet").value) : dispositivos;
        if (!vehicles.length) { $("recVehicle").add(new Option("Sin vehículos en esta flota", "")); return; }
        $("recVehicle").add(new Option("Selecciona un vehículo", ""));
        for (const gps of vehicles) $("recVehicle").add(new Option(`${gps.deviceName || gps.vehicleName || gps.imei} · ${gps.imei}`, String(gps.imei)));
        if ([...$("recVehicle").options].some(o => o.value === selected)) $("recVehicle").value = selected;
    }
    function populateFleets() {
        const select = $("recFleet"), selected = select.value;
        select.replaceChildren(new Option("Todas las unidades", ""), new Option("Sin flota", "sin-flota"));
        for (const fleet of window.fleetStore?.items || []) select.add(new Option(fleet.base || fleet.nombre, String(fleet.id)));
        if ([...select.options].some(option => option.value === selected)) select.value = selected;
        populateVehicles();
    }
    $("recFleet").addEventListener("change", () => { $("recVehicle").value = ""; populateVehicles(); });
    document.addEventListener("fleetschanged", populateFleets);
    document.addEventListener("fleetdeviceschanged", populateVehicles);
    populateFleets();
    const loadVehicles = cargarDispositivos;
    cargarDispositivos = async function () { await loadVehicles(); populateVehicles(); };
    populateVehicles();
    const showView = mostrarVista;
    mostrarVista = function (view) {
        showView(view);
        if (view === "kilometraje") {
            populateVehicles();
            ensureRouteMap();
            requestAnimationFrame(() => mapaRuta.invalidateSize());
        } else pause();
    };
    function ensureRouteMap() {
        asegurarMapaRuta();
        if (mapaRuta && !trafficReady) {
            trafficReady = true;
            window.installRouteLayers(mapaRuta, document.querySelector("#routeShell .rec-map-area"));
            new ResizeObserver(() => mapaRuta.invalidateSize()).observe($("routeShell"));
        }
    }
    function pause() {
        state.playing = false;
        cancelAnimationFrame(state.raf);
        $("recPlay").textContent = "▶ Reproducir";
    }
    function clearRoute() {
        pause();
        for (const layer of state.layers) if (mapaRuta) mapaRuta.removeLayer(layer);
        Object.assign(state, {points: [], trips: [], layers: [], marker: null, track: null, stops: null, index: 0});
        $("recPlay").disabled = $("recProgress").disabled = true;
        $("recProgress").max = $("recProgress").value = "0";
        $("recPointSpeed").textContent = "— km/h";
        $("recPointTime").textContent = "Sin recorrido";
        $("recPointInfo").textContent = "Se muestran los puntos GPS registrados, sin inventar posiciones.";
        $("recSummary").hidden = true;
        $("recEmpty").hidden = false;
    }
    function add(layer) { state.layers.push(layer); return layer.addTo(mapaRuta); }
    function pointIcon(p) { return iconoVehiculo({...state.vehicle, status: "1", speed: p.speed, accStatus: p.accStatus, direction: p.direction}); }
    function showPoint(index, follow = false) {
        if (!state.points.length) return;
        state.index = Math.max(0, Math.min(state.points.length - 1, index));
        const p = state.points[state.index];
        state.marker.setLatLng([p.lat, p.lng]).setIcon(pointIcon(p));
        $("recProgress").value = String(state.index);
        $("recPointSpeed").textContent = `${p.speed.toFixed(0)} km/h`;
        $("recPointTime").textContent = horaLocal(p.gpsTime);
        $("recPointInfo").textContent = `Punto ${state.index + 1} de ${state.points.length} · ${posText(p)} · ACC ${String(p.accStatus) === "1" ? "encendido" : String(p.accStatus) === "0" ? "apagado" : "sin dato"}`;
        state.marker.setPopupContent(`<strong>${escapeHtml(horaLocal(p.gpsTime))}</strong><br>${p.speed.toFixed(0)} km/h<br>${posText(p)}`);
        if (follow && !mapaRuta.getBounds().pad(-0.15).contains([p.lat, p.lng])) mapaRuta.panTo([p.lat, p.lng], {animate: false});
    }
    function play() {
        if (state.playing) { pause(); return; }
        if (state.points.length < 2) return;
        if (state.index === state.points.length - 1) showPoint(0, true);
        state.clock = state.points[state.index].time;
        state.playing = true;
        $("recPlay").textContent = "Ⅱ Pausar";
        let previous = performance.now();
        const tick = now => {
            if (!state.playing) return;
            state.clock += (now - previous) * Number($("recRate").value);
            previous = now;
            let index = state.index;
            while (index + 1 < state.points.length && state.points[index + 1].time <= state.clock) index++;
            if (index !== state.index) showPoint(index, $("recFollow").checked);
            if (index === state.points.length - 1) { pause(); $("recPlay").textContent = "↻ Repetir"; return; }
            state.raf = requestAnimationFrame(tick);
        };
        state.raf = requestAnimationFrame(tick);
    }
    function fitRoute() {
        if (state.points.length) mapaRuta.fitBounds(state.points.map(p => [p.lat, p.lng]), {paddingTopLeft: [65, Math.min(250, mapaRuta.getSize().y * 0.3)], paddingBottomRight: [35, 45], maxZoom: 16});
    }
    function drawTrack() {
        if (state.track) { mapaRuta.removeLayer(state.track); state.layers = state.layers.filter(l => l !== state.track); }
        state.track = L.featureGroup();
        if ($("recSpeedColors").checked) {
            for (let i = 1; i < state.points.length; i++) {
                const a = state.points[i - 1], b = state.points[i];
                L.polyline([[a.lat, a.lng], [b.lat, b.lng]], {color: b.speed < 20 ? "#edb53d" : b.speed < 60 ? "#3889ff" : "#e35d66", weight: 5, opacity: 0.9}).addTo(state.track);
            }
        } else if (state.points.length) L.polyline(state.points.map(p => [p.lat, p.lng]), {color: "#337cff", weight: 5, opacity: 0.9}).addTo(state.track);
        state.layers.push(state.track);
        if ($("recShowTrack").checked) state.track.addTo(mapaRuta);
    }
    function distance(a, b) { return L.latLng(a.lat, a.lng).distanceTo(L.latLng(b.lat, b.lng)); }
    function detectStops(points, minMinutes) {
        const stops = [];
        let group = [];
        function finish() {
            if (group.length > 1 && group.at(-1).time - group[0].time >= minMinutes * 60000) stops.push({start: group[0], end: group.at(-1), duration: group.at(-1).time - group[0].time});
            group = [];
        }
        for (const p of points) {
            if (p.speed > 1) { finish(); continue; }
            if (group.length && (p.time - group.at(-1).time > 15 * 60000 || distance(group[0], p) > 80)) finish();
            group.push(p);
        }
        finish();
        return stops;
    }
    function jumpToTime(time) {
        pause();
        let index = state.points.findIndex(p => p.time >= time);
        if (index < 0) index = state.points.length - 1;
        showPoint(index, true);
        if (state.points[index]) mapaRuta.setView([state.points[index].lat, state.points[index].lng], Math.max(mapaRuta.getZoom(), 15));
    }
    function drawStops() {
        if (state.stops) { mapaRuta.removeLayer(state.stops); state.layers = state.layers.filter(l => l !== state.stops); }
        state.stops = L.layerGroup();
        const stops = detectStops(state.points, Number($("recMinStop").value));
        $("recStopCount").textContent = String(stops.length);
        $("recStopList").replaceChildren();
        for (const [i, stop] of stops.entries()) {
            L.marker([stop.start.lat, stop.start.lng], {icon: L.divIcon({className: "rec-stop-icon", html: String(i + 1), iconSize: [25, 25], iconAnchor: [12, 12]})}).bindPopup(`<strong>Parada estimada ${i + 1}</strong><br>${escapeHtml(horaLocal(stop.start.gpsTime))}<br>${duration(stop.duration)}`).addTo(state.stops);
            const button = document.createElement("button");
            button.className = "rec-trip";
            button.innerHTML = `<strong>Parada ${i + 1} · ${duration(stop.duration)}</strong><br>${escapeHtml(horaLocal(stop.start.gpsTime))}<small>${posText(stop.start)}</small>`;
            button.addEventListener("click", () => jumpToTime(stop.start.time));
            $("recStopList").append(button);
        }
        if (!stops.length) $("recStopList").textContent = "Sin paradas con el filtro seleccionado.";
        state.layers.push(state.stops);
        if ($("recShowStops").checked) state.stops.addTo(mapaRuta);
    }
    function showTrips(trips) {
        $("rutaViajes").textContent = String(trips.length);
        $("listaViajes").replaceChildren();
        trips.forEach((trip, i) => {
            const button = document.createElement("button");
            button.className = "rec-trip";
            button.innerHTML = `<strong>Viaje ${i + 1} · ${(Number(trip.distance || 0) / 1000).toFixed(2)} km</strong><br>${escapeHtml(horaLocal(trip.startTime))}<br>${escapeHtml(horaLocal(trip.endTime))}<small>${duration(Number(trip.runTimeSecond || 0) * 1000)} · Promedio ${Number(trip.avgSpeed || 0).toFixed(1)} km/h</small>`;
            button.addEventListener("click", () => {
                const begin = timeOf(trip.startTime), end = timeOf(trip.endTime);
                const segment = state.points.filter(p => p.time >= begin && p.time <= end);
                if (segment.length) {
                    pause();
                    showPoint(state.points.indexOf(segment[0]));
                    mapaRuta.fitBounds(segment.map(p => [p.lat, p.lng]), {padding: [55, 55], maxZoom: 16});
                }
            });
            $("listaViajes").append(button);
        });
        if (!trips.length) $("listaViajes").textContent = "Sin viajes oficiales en este intervalo.";
    }
    function render(data) {
        const begin = timeOf(data.inicioUTC), end = timeOf(data.finUTC);
        state.points = (Array.isArray(data.puntos) ? data.puntos : []).map(p => ({...p, lat: Number(p.lat), lng: Number(p.lng), speed: Math.max(0, Number(p.gpsSpeed) || 0), time: timeOf(p.gpsTime)}))
            .filter(p => Number.isFinite(p.lat) && Number.isFinite(p.lng) && Math.abs(p.lat) <= 90 && Math.abs(p.lng) <= 180 && !(p.lat === 0 && p.lng === 0) && Number.isFinite(p.time) && (!Number.isFinite(begin) || p.time >= begin) && (!Number.isFinite(end) || p.time <= end))
            .sort((a, b) => a.time - b.time);
        state.trips = Array.isArray(data.viajes) ? [...data.viajes].sort((a, b) => timeOf(a.startTime) - timeOf(b.startTime)) : [];
        const estimated = data.fuenteKilometraje === "geometrica";
        $("rutaKm").textContent = `${Number(estimated ? data.kilometrosGeometricos : data.kilometros || 0).toFixed(2)} km${estimated ? " est." : ""}`;
        $("rutaMaxVel").textContent = `${Number(data.maxVelocidad || 0).toFixed(1)} km/h`;
        $("rutaPromVel").textContent = `${Number(data.velocidadPromedioPuntos || 0).toFixed(1)} km/h`;
        $("rutaPuntos").textContent = String(state.points.length);
        $("recSummary").hidden = false;
        showTrips(state.trips);
        if (!state.points.length) {
            $("recFirstTime").textContent = $("recLastTime").textContent = "Sin puntos GPS";
            $("recFirstPosition").textContent = $("recLastPosition").textContent = "";
            $("recEmpty").textContent = "No hay puntos GPS en el intervalo consultado.";
            status("Consulta completada sin puntos GPS para reproducir.");
            drawStops();
            return;
        }
        const first = state.points[0], last = state.points.at(-1);
        $("recFirstTime").textContent = horaLocal(first.gpsTime);
        $("recLastTime").textContent = horaLocal(last.gpsTime);
        $("recFirstPosition").textContent = posText(first);
        $("recLastPosition").textContent = posText(last);
        drawTrack();
        for (const [p, text, color] of [[first, "Inicio", "#269b63"], [last, "Fin", "#d95763"]]) {
            add(L.marker([p.lat, p.lng], {icon: L.divIcon({className: "rec-end-icon", html: `<span style="background:${color};border-radius:50%;width:100%;height:100%;text-align:center">${text[0]}</span>`, iconSize: [28, 28], iconAnchor: [14, 14]})}).bindPopup(`<strong>${text}</strong><br>${escapeHtml(horaLocal(p.gpsTime))}`));
        }
        drawStops();
        state.marker = add(L.marker([first.lat, first.lng], {icon: pointIcon(first), zIndexOffset: 1000, title: "Vehículo en reproducción"}).bindPopup(""));
        $("recEmpty").hidden = true;
        $("recProgress").max = String(state.points.length - 1);
        $("recProgress").disabled = false;
        $("recPlay").disabled = state.points.length < 2;
        showPoint(0);
        requestAnimationFrame(() => { mapaRuta.invalidateSize(); fitRoute(); });
        status(`${state.points.length} puntos · ${state.trips.length} viajes oficiales. ${(data.advertencias || []).join(" ")}`);
    }
    async function search(imei, name, date, start, end, endDate = date) {
        state.request?.abort();
        const generation = ++state.generation;
        state.request = new AbortController();
        ensureRouteMap();
        clearRoute();
        state.vehicle = dispositivos.find(item => String(item.imei) === String(imei)) || {imei, deviceName: name};
        $("recEmpty").textContent = "Consultando recorrido en Tracksolid…";
        $("tituloRuta").textContent = name;
        $("tituloRuta").title = `${date} ${start.slice(0, 5)} → ${endDate} ${end.slice(0, 5)}`;
        $("recSearch").disabled = true;
        status("Consultando puntos GPS y viajes oficiales…");
        try {
            const params = new URLSearchParams({fecha: date, fecha_fin: endDate, hora_inicio: start, hora_fin: end});
            const data = await fetchJSON(`/api/ruta-dia/${encodeURIComponent(imei)}?${params}`, {signal: state.request.signal});
            if (generation !== state.generation) return;
            if (Number(data.code) !== 0) throw new Error(data.message || "No se pudo consultar el recorrido.");
            render(data);
        } catch (error) {
            if (generation !== state.generation || error.name === "AbortError") return;
            $("recEmpty").textContent = "No se pudo cargar el recorrido.";
            status(error.message, true);
        } finally { if (generation === state.generation) $("recSearch").disabled = false; }
    }
    $("recForm").addEventListener("submit", event => {
        event.preventDefault();
        const option = $("recVehicle").selectedOptions[0];
        if (!option?.value) { status("Selecciona un vehículo.", true); return; }
        if (`${$("fechaKilometraje").value}T${$("recStart").value}` > `${$("fechaFinKilometraje").value}T${$("recEnd").value}`) { status("La fecha y hora de inicio deben ser anteriores al fin.", true); return; }
        search(option.value, option.textContent.split(" · ")[0], $("fechaKilometraje").value, $("recStart").value + ":00", $("recEnd").value + ":59", $("fechaFinKilometraje").value);
    });
    verRutaDia = async function (imei, name, date, endDate = date, start = "00:00", end = "23:59") {
        const fleet = window.fleetForVehicle?.(imei);
        $("recFleet").value = fleet ? String(fleet.id) : "sin-flota";
        populateVehicles();
        $("recVehicle").value = String(imei);
        $("fechaKilometraje").value = date;
        $("fechaFinKilometraje").value = endDate;
        $("recPreset").value = "custom";
        $("recStart").value = start; $("recEnd").value = end;
        $("vistaKilometraje").scrollIntoView({behavior: "smooth"});
        await search(imei, name, date, start + ":00", end + ":59", endDate);
    };
    $("recPreset").addEventListener("change", () => {
        if ($("recPreset").value !== "custom") {
            const date = new Date();
            if ($("recPreset").value === "yesterday") date.setDate(date.getDate() - 1);
            $("fechaKilometraje").value = localDate(date);
            $("fechaFinKilometraje").value = localDate(date);
            $("recStart").value = "00:00"; $("recEnd").value = "23:59";
        }
    });
    for (const id of ["fechaKilometraje", "fechaFinKilometraje"]) {
        $(id).max = localDate(new Date());
        if (!$(id).value) $(id).value = localDate(new Date());
        $(id).addEventListener("change", () => { $("recPreset").value = "custom"; });
    }
    $("recForm").addEventListener("change", () => { pause(); if (state.points.length) status("Parámetros modificados. Pulsa «Buscar recorrido» para actualizar el mapa."); });
    $("recReset").addEventListener("click", () => {
        state.request?.abort(); ++state.generation;
        $("recSearch").disabled = false;
        $("recStart").value = "00:00"; $("recEnd").value = "23:59";
        $("fechaKilometraje").value = localDate(new Date()); $("fechaFinKilometraje").value = localDate(new Date()); $("recPreset").value = "today";
        clearRoute(); status("Selecciona un vehículo y busca su recorrido."); $("recEmpty").textContent = "Elige un vehículo y pulsa «Buscar recorrido».";
        $("tituloRuta").textContent = "Recorrido del vehículo";
    });
    $("recPlay").addEventListener("click", play);
    $("recProgress").addEventListener("input", () => { pause(); showPoint(Number($("recProgress").value), $("recFollow").checked); });
    $("recFit").addEventListener("click", fitRoute);
    $("recSpeedColors").addEventListener("change", () => { if (state.points.length) drawTrack(); });
    $("recMinStop").addEventListener("change", () => { if (mapaRuta) drawStops(); });
    for (const [id, key] of [["recShowTrack", "track"], ["recShowStops", "stops"]]) $(id).addEventListener("change", () => { if (state[key]) { if ($(id).checked) state[key].addTo(mapaRuta); else mapaRuta.removeLayer(state[key]); } });
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
    const routeShell = $("routeShell"), fullButton = $("recFullscreen");
    function updateFull() {
        const active = document.fullscreenElement === routeShell || routeShell.classList.contains("expanded");
        fullButton.textContent = active ? "⛶ Salir de pantalla completa" : "⛶ Pantalla completa";
        fullButton.setAttribute("aria-pressed", String(active));
        document.body.classList.toggle("map-expanded", active);
        if (mapaRuta) requestAnimationFrame(() => mapaRuta.invalidateSize());
    }
    fullButton.addEventListener("click", async () => {
        ensureRouteMap();
        if (document.fullscreenElement === routeShell) await document.exitFullscreen();
        else if (routeShell.classList.contains("expanded")) routeShell.classList.remove("expanded");
        else { try { if (!routeShell.requestFullscreen) throw new Error(); await routeShell.requestFullscreen(); } catch (_) { routeShell.classList.add("expanded"); } }
        updateFull();
    });
    document.addEventListener("fullscreenchange", updateFull);
    document.addEventListener("keydown", e => { if (e.key === "Escape" && routeShell.classList.contains("expanded")) { routeShell.classList.remove("expanded"); updateFull(); } });

    // Mapa público superpuesto; TrafficLayer oficial si se configura una clave.
    const mapsKey = JSON.parse($("googleMapsConfig").textContent || '""');
    let googleLoading;
    function loadGoogle() {
        if (window.google?.maps?.TrafficLayer) return Promise.resolve();
        if (!googleLoading) googleLoading = new Promise((resolve, reject) => {
            const script = document.createElement("script");
            const timer = setTimeout(() => reject(new Error("Google Maps no respondió. Revisa la clave y la conexión.")), 20000);
            window.tracksolidGoogleReady = () => { clearTimeout(timer); resolve(); };
            script.src = "https://maps.googleapis.com/maps/api/js?" + new URLSearchParams({key: mapsKey, callback: "tracksolidGoogleReady", loading: "async", v: "weekly", language: "es"});
            script.onerror = () => { clearTimeout(timer); reject(new Error("No se pudo cargar Google Maps.")); };
            script.async = true;
            document.head.append(script);
        });
        return googleLoading;
    }
    function installTraffic(map, toolbar) {
        window.installGoogleMapOverlay(map, toolbar);
        if (!mapsKey) return;
        const button = document.createElement("button");
        button.className = "traffic-button"; button.type = "button"; button.textContent = "Tráfico Google"; button.setAttribute("aria-pressed", "false"); toolbar.append(button);
        let active = false, canvas, gmap, traffic;
        map.on("trafficproviderchange", event => {
            if (event.provider !== "google" && active) {
                active = false; canvas.hidden = true; traffic.setMap(null);
                button.setAttribute("aria-pressed", "false");
            }
        });
        const position = () => {
            if (!canvas) return;
            const size = map.getSize(); L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
            canvas.style.width = size.x + "px"; canvas.style.height = size.y + "px";
            const c = map.getCenter();
            google.maps.event.trigger(gmap, "resize");
            gmap.moveCamera({center: {lat: c.lat, lng: c.lng}, zoom: map.getZoom(), heading: 0, tilt: 0});
        };
        button.addEventListener("click", async () => {
            button.disabled = true;
            try {
                await loadGoogle();
                if (!gmap) {
                    const pane = map.getPane("googleTraffic") || map.createPane("googleTraffic");
                    pane.style.zIndex = "250";
                    canvas = L.DomUtil.create("div", "google-traffic-canvas", pane);
                    const size = map.getSize(); canvas.style.width = size.x + "px"; canvas.style.height = size.y + "px";
                    const c = map.getCenter();
                    gmap = new google.maps.Map(canvas, {center: {lat: c.lat, lng: c.lng}, zoom: map.getZoom(), disableDefaultUI: true, gestureHandling: "none", keyboardShortcuts: false, clickableIcons: false, mapTypeId: "roadmap"});
                    traffic = new google.maps.TrafficLayer({autoRefresh: true});
                    map.on("move zoom resize", position);
                }
                active = !active; canvas.hidden = !active; traffic.setMap(active ? gmap : null);
                if (active) { map.fire("trafficproviderchange", {provider: "google"}); position(); }
                button.setAttribute("aria-pressed", String(active));
                button.title = "Tráfico actual sobre el mapa de Google";
            } catch (error) { button.title = error.message; button.textContent = "No se pudo cargar tráfico"; }
            finally { button.disabled = false; }
        });
    }


    const originalPanel = $("tracksolidPanel"), originalFull = $("tracksolidFullscreen");
    function updateOriginalFullscreen() {
        const active = document.fullscreenElement === originalPanel || originalPanel.classList.contains("expanded");
        originalFull.textContent = active ? "⛶ Salir de pantalla completa" : "⛶ Pantalla completa";
        originalFull.setAttribute("aria-pressed", String(active));
        document.body.classList.toggle("tracksolid-expanded", originalPanel.classList.contains("expanded"));
    }
    originalFull.addEventListener("click", async () => {
        if (document.fullscreenElement === originalPanel) await document.exitFullscreen();
        else if (originalPanel.classList.contains("expanded")) originalPanel.classList.remove("expanded");
        else {
            try {
                if (!originalPanel.requestFullscreen) throw new Error();
                await originalPanel.requestFullscreen();
            } catch (_) { originalPanel.classList.add("expanded"); }
        }
        updateOriginalFullscreen();
    });
    document.addEventListener("fullscreenchange", updateOriginalFullscreen);
    document.addEventListener("keydown", event => {
        if (event.key === "Escape" && originalPanel.classList.contains("expanded")) {
            originalPanel.classList.remove("expanded"); updateOriginalFullscreen();
        }
    });
})();
