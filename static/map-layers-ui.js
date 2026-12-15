/* El mismo selector de capas para Monitoreo y Recorridos. */
(() => {
    let serial = 0;
    const svg = path => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
    const layers = svg('<path d="m3 8 9-5 9 5-9 5-9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>');
    const icons = {
        map:'<path d="m9 18-6 3V6l6-3 6 3 6-3v15l-6 3-6-3Z"/><path d="M9 3v15m6-12v15"/>',
        satellite:'<path d="m3 19 6-9 4 5 3-4 5 8H3Z"/><circle cx="16" cy="5" r="2"/>',
        terrain:'<path d="m2 20 7-15 4 8 3-5 6 12H2Z"/><path d="m6 11 3 2 3-2"/>',
        climate:'<path d="M3 8h13a3 3 0 1 0-3-3M2 12h17a3 3 0 1 1-3 3M4 17h5a2 2 0 1 1-2 2"/>',
        wind:'<path d="M3 8h13a3 3 0 1 0-3-3M2 12h17a3 3 0 1 1-3 3M4 17h5a2 2 0 1 1-2 2"/>',
        rain:'<path d="M6 15a4 4 0 1 1 1-8 6 6 0 0 1 11 3 3 3 0 0 1 0 6M7 18l-1 3m6-3-1 3m6-3-1 3"/>',
        clouds:'<path d="M6 18a5 5 0 0 1-1-10 7 7 0 0 1 13 3 4 4 0 0 1 0 8H6Z"/>',
        gust:'<path d="M2 7h12a3 3 0 1 0-3-3M2 12h18M2 17h12a3 3 0 1 1-3 3"/>',
        pressure:'<circle cx="12" cy="12" r="8"/><path d="m12 12 4-4M6 12h1m10 0h1M12 6v1M8 8l1 1m7 7-1-1"/>',
        traffic:'<path d="M7 3v18m10-18v18M12 3v3m0 4v4m0 4v3"/>',
        street:'<circle cx="12" cy="4" r="2"/><path d="m9 21 2-7m4 7-2-7M8 8h8l-2 6h-4L8 8Z"/>',
        streets:'<path d="M4 3v18M14 3v18M3 8h18M3 17h18M20 3v18"/>'
    };
    window.installMapLayersUI = function (menu) {
        if (!menu || menu.dataset.layersReady) return;
        menu.dataset.layersReady = 'true';
        const summary = menu.querySelector('summary'), panel = menu.querySelector('.map-layer-panel');
        if (!summary || !panel) return;
        const id = panel.id || `map-layers-${++serial}`; panel.id = id;
        summary.innerHTML = layers + '<span>Capas</span>';
        summary.setAttribute('aria-controls', id); summary.setAttribute('aria-expanded', 'false');
        const heading = panel.querySelector('.map-layer-heading');
        const close = document.createElement('button'); close.type = 'button'; close.className = 'map-layers-close';
        close.setAttribute('aria-label', 'Cerrar capas'); close.innerHTML = svg('<path d="m6 6 12 12M6 18 18 6"/>'); heading.append(close);
        const backdrop = document.createElement('button'); backdrop.type = 'button'; backdrop.className = 'map-layers-backdrop';
        backdrop.hidden = true; backdrop.setAttribute('aria-label', 'Cerrar capas'); menu.after(backdrop);
        // Solo se agrupan los botones existentes: conservan sus eventos, IDs y valores.
        const choices = panel.querySelector('.map-layer-tiles');
        choices.classList.add('hp-layer-groups');
        const groups = {};
        for (const [key,title] of [['base','Mapa'],['google','Google Maps'],['weather','Clima']]) {
            const label = document.createElement('p'); label.className = 'map-layer-group-title'; label.textContent = title;
            const grid = document.createElement('div'); grid.className = 'hp-layer-grid'; grid.dataset.layerGroup = key;
            choices.append(label,grid); groups[key] = grid;
        }
        function decorate() {
            [...choices.children].filter(element => element.tagName === 'BUTTON').forEach(button => {
                const key = button.dataset.layer || button.dataset.weatherLayer || '';
                const isWeather = button.hasAttribute('data-weather-layer') || ['wind','rain','clouds','temp','gust','pressure'].includes(key);
                const isGoogle = key === 'google' || button.id === 'googleStreetsTile' || button.querySelector('[class*="preview-google-"]');
                groups[isWeather ? 'weather' : isGoogle ? 'google' : 'base'].append(button);
            });
            panel.querySelectorAll('.layer-preview').forEach(preview => {
                if (preview.dataset.iconReady || preview.classList.contains('preview-temp')) return;
                const name = [...preview.classList].find(name => name.startsWith('preview-'))?.slice(8);
                const key = name === 'google-streets' ? 'streets' : name?.replace('google-', '');
                if (icons[key]) { preview.dataset.iconReady = 'true'; preview.innerHTML = svg(icons[key]); }
            });
        }
        function sync() {
            const modal = menu.open && matchMedia('(max-width:767px), (max-width:900px) and (orientation:portrait)').matches;
            backdrop.hidden = !modal;
            summary.setAttribute('aria-expanded', String(menu.open));
            if (modal) { panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true'); panel.setAttribute('aria-label', 'Capas del mapa'); }
            else { panel.removeAttribute('role'); panel.removeAttribute('aria-modal'); }
        }
        function dismiss() { menu.open = false; sync(); if (summary.getClientRects().length) summary.focus({preventScroll:true}); }
        close.addEventListener('click', dismiss); backdrop.addEventListener('click', dismiss);
        menu.addEventListener('toggle', () => {
            sync();
            if (menu.open && matchMedia('(max-width:767px), (max-width:900px) and (orientation:portrait)').matches) close.focus({preventScroll:true});
            else if (!menu.open && panel.contains(document.activeElement) && summary.getClientRects().length) summary.focus({preventScroll:true});
        });
        panel.addEventListener('keydown', event => {
            if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); dismiss(); }
            if (event.key !== 'Tab' || panel.getAttribute('aria-modal') !== 'true') return;
            const items = [...panel.querySelectorAll('button,input,select')].filter(item => !item.disabled && item.tabIndex >= 0 && !item.classList.contains('sr-only') && item.getClientRects().length && !item.closest('[hidden]'));
            const first = items[0], last = items.at(-1);
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
            else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
        });
        document.addEventListener('click', event => { if (menu.open && !menu.contains(event.target) && event.target !== backdrop) { menu.open = false; sync(); } });
        new MutationObserver(decorate).observe(panel, {childList:true, subtree:true});
        matchMedia('(max-width:767px), (max-width:900px) and (orientation:portrait)').addEventListener('change', sync);
        decorate(); sync();
    };
})();
