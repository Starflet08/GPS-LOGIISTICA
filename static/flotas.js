/* Administración de flotas locales; la API impide asignaciones duplicadas. */
(() => {
    const $ = id => document.getElementById(id);
    const store = window.fleetStore = {items: [], ready: false, error: null};
    let selected = null, busy = false;
    const message = (text, error = false) => { $("fleetManagerStatus").textContent = text; $("fleetManagerStatus").classList.toggle("error", error); };
    async function api(path, method = "GET", data) {
        const response = await fetch(path, {cache: "no-store", method, headers: {"Content-Type": "application/json"}, ...(data ? {body: JSON.stringify(data)} : {})});
        const result = await response.json();
        if (!response.ok || result.error) throw new Error(result.error || "No se pudo guardar la flota.");
        return result;
    }
    window.vehiclesForFleet = (devices, id) => {
        if (!id) return devices;
        const assigned = new Set(store.items.flatMap(fleet => fleet.vehiculos.map(vehicle => String(vehicle.imei))));
        if (id === "sin-flota") return devices.filter(vehicle => !assigned.has(String(vehicle.imei)));
        const members = new Set((store.items.find(fleet => String(fleet.id) === String(id))?.vehiculos || []).map(vehicle => String(vehicle.imei)));
        return devices.filter(vehicle => members.has(String(vehicle.imei)));
    };
    window.fleetForVehicle = imei => store.items.find(fleet => fleet.vehiculos.some(vehicle => String(vehicle.imei) === String(imei)));
    function selectFleet(id) {
        selected = id;
        const fleet = store.items.find(item => item.id === id);
        $("fleetEditorTitle").textContent = fleet ? "Editar flota" : "Crear flota";
        $("fleetName").value = fleet?.nombre || "";
        $("deleteFleet").hidden = $("fleetMembersSection").hidden = !fleet;
        render();
    }
    function render() {
        const list = $("fleetList"); list.replaceChildren();
        const query = $("fleetBaseFilter").value.trim().toLocaleLowerCase("es-MX");
        const filtered = store.items.filter(fleet => (fleet.base || fleet.nombre).toLocaleLowerCase("es-MX").includes(query));
        for (const fleet of filtered) {
            const button = document.createElement("button"); button.type = "button"; button.className = "fleet-list-item"; button.disabled = busy;
            button.classList.toggle("selected", fleet.id === selected);
            const name = document.createElement("strong"), count = document.createElement("small");
            name.textContent = fleet.nombre; count.textContent = `${fleet.vehiculos.length} vehículos`;
            button.append(name, count); button.onclick = () => selectFleet(fleet.id); list.append(button);
        }
        if (!filtered.length) list.textContent = store.error ? "No se pudo cargar la lista de flotas." : "No hay flotas en esta vista. Crea una para comenzar.";
        const fleet = store.items.find(item => item.id === selected);
        $("fleetMembers").replaceChildren();
        if (!fleet) return;
        const available = window.vehiclesForFleet(dispositivos, "sin-flota");
        const select = $("availableFleetVehicle");
        select.replaceChildren(new Option(available.length ? "Selecciona un vehículo" : "No hay vehículos sin flota disponibles", ""));
        available.forEach(vehicle => select.add(new Option(vehicle.deviceName || vehicle.vehicleName || vehicle.imei, String(vehicle.imei))));
        $("addFleetVehicle").querySelector("button").disabled = busy || !available.length;
        for (const vehicle of fleet.vehiculos) {
            const row = document.createElement("div"); row.className = "fleet-member";
            const text = document.createElement("div"), name = document.createElement("strong"), imei = document.createElement("small");
            name.textContent = dispositivos.find(item => String(item.imei) === vehicle.imei)?.deviceName || vehicle.nombre;
            imei.textContent = `IMEI ${vehicle.imei}`; text.append(name, imei);
            const button = document.createElement("button"); button.type = "button"; button.className = "boton"; button.textContent = "Quitar de la flota"; button.disabled = busy;
            button.onclick = () => mutate(() => api(`/api/flotas/${fleet.id}/vehiculos/${encodeURIComponent(vehicle.imei)}`, "DELETE"), "Vehículo retirado de la flota. Ya puede agregarse a otra.");
            row.append(text, button); $("fleetMembers").append(row);
        }
        if (!fleet.vehiculos.length) $("fleetMembers").textContent = "Esta flota aún no tiene vehículos.";
    }
    async function load() {
        try {
            const result = await api("/api/flotas"); store.items = result.flotas; store.error = null; store.ready = true;
            if (selected !== null && !store.items.some(fleet => fleet.id === selected)) selectFleet(null);
            render(); document.dispatchEvent(new Event("fleetschanged"));
        } catch (error) { store.error = error.message; store.ready = false; message(error.message + " Recarga la página para reintentar.", true); render(); document.dispatchEvent(new Event("fleetschanged")); throw error; }
    }
    async function mutate(action, success) {
        if (busy) return;
        busy = true;
        $("vistaFlotas").querySelectorAll("button").forEach(button => button.disabled = true);
        try {
            await action(); await load(); message(success);
        } catch (error) { message(error.message, true); }
        finally { busy = false; $("vistaFlotas").querySelectorAll("button").forEach(button => button.disabled = false); render(); }
    }
    $("newFleet").onclick = () => { selectFleet(null); message("Escribe el nombre de la base para crear su flota."); $("fleetName").focus(); };
    $("fleetBaseFilter").oninput = render;
    $("fleetEditor").onsubmit = event => {
        event.preventDefault();
        const data = {base: $("fleetName").value.trim()};
        mutate(async () => {
            const result = await api(selected === null ? "/api/flotas" : `/api/flotas/${selected}`, selected === null ? "POST" : "PATCH", data);
            selected = result.id;
            $("fleetEditorTitle").textContent = "Editar flota";
            $("deleteFleet").hidden = $("fleetMembersSection").hidden = false;
        }, "Flota guardada.");
    };
    $("deleteFleet").onclick = () => {
        const fleet = store.items.find(item => item.id === selected);
        if (!fleet || !confirm(`¿Eliminar la flota «${fleet.nombre}»? Sus vehículos quedarán sin flota; sus GPS seguirán en Tracksolid.`)) return;
        mutate(async () => { await api(`/api/flotas/${selected}`, "DELETE"); selectFleet(null); }, "Flota eliminada. Los vehículos quedaron disponibles.");
    };
    $("addFleetVehicle").onsubmit = event => {
        event.preventDefault();
        if (selected === null || !$("availableFleetVehicle").value) return;
        mutate(() => api(`/api/flotas/${selected}/vehiculos`, "POST", {imei: $("availableFleetVehicle").value}), "Vehículo agregado a la flota.");
    };
    const originalLoad = cargarDispositivos;
    cargarDispositivos = async function () { await originalLoad(); render(); document.dispatchEvent(new Event("fleetdeviceschanged")); };
    document.addEventListener("visibilitychange", () => { if (!document.hidden && !busy) load().catch(() => {}); });
    load().catch(() => {});
})();
