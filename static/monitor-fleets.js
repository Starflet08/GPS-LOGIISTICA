(() => {
    const container = document.getElementById("monitorFleetFilter");
    const select = document.getElementById("monitorFleet");

    function refreshView(fit = false) {
        const visible = filtrarFlotaMonitor(dispositivos);
        if (dispositivoSeleccionado && !visible.some(vehicle => String(vehicle.imei) === String(dispositivoSeleccionado.imei))) {
            limpiarSeleccionMonitor();
        }
        const text = document.getElementById("buscar").value.toLowerCase();
        mostrarLista(dispositivos.filter(vehicle => JSON.stringify(vehicle).toLowerCase().includes(text)));
        actualizarFlotaVisual();
        actualizarMarcadoresMonitor();
        if (fit) encuadrarVehiculos();
    }

    function updateOptions() {
        const previous = select.value;
        const fleets = window.fleetStore?.ready
            ? window.fleetStore.items.filter(fleet => fleet.vehiculos?.length > 0)
            : [];
        select.replaceChildren(new Option("Todas las unidades", ""));
        fleets.forEach(fleet => select.add(new Option(fleet.nombre, String(fleet.id))));
        select.value = fleets.some(fleet => String(fleet.id) === previous) ? previous : "";
        container.hidden = !fleets.length;
        if (previous !== select.value) limpiarSeleccionMonitor();
        refreshView(previous !== select.value);
    }

    select.addEventListener("change", () => {
        limpiarSeleccionMonitor();
        refreshView(true);
    });
    document.addEventListener("fleetschanged", updateOptions);
    document.addEventListener("fleetdeviceschanged", updateOptions);
    updateOptions();
})();
