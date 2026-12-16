const CACHE = 'tracksolid-pwa-9599f7d11a0832fb';
const ASSETS = ["/static/brand-identity.css", "/static/control/vendor/chart.umd.min.js", "/static/control-loading.css", "/static/control-refresh.js", "/static/flotas-page.css", "/static/flotas.js", "/static/fuel-levels.css", "/static/fuel-levels.js", "/static/google-map-layer.js", "/static/gps-view.css", "/static/hp-navigation.css", "/static/hp-navigation.js", "/static/hp-shell.css", "/static/hp-shell.js", "/static/hp-theme.js", "/static/icons/apple-touch-icon.png", "/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/icons/icon-maskable.png", "/static/icons/logistica-hp-1024.png", "/static/icons/logistica-hp-180.png", "/static/icons/logistica-hp-192.png", "/static/icons/logistica-hp-512.png", "/static/icons/logistica-hp-maskable.png", "/static/icons/logistica-hp-maskable.svg", "/static/icons/logistica-hp.svg", "/static/interfaz.css", "/static/login-reference.css", "/static/manifest.json", "/static/map-layers-ui.js", "/static/map-layers.css", "/static/mobile.css", "/static/monitor-fleets.js", "/static/monitor-refresh.js", "/static/offline.html", "/static/password-visibility.css", "/static/password-visibility.js", "/static/pdf-viewer.css", "/static/pdf-viewer.js", "/static/permissions.js", "/static/pwa-design.css", "/static/pwa.js", "/static/recorridos.css", "/static/recorridos.js", "/static/route-layers.js", "/static/settings-menu.css", "/static/users.css", "/static/users.js", "/static/vehicle-cutouts.css", "/static/vehicle-documents.css", "/static/vehicle-documents.js", "/static/vendor/pdfjs/jbig2_nowasm_fallback.js", "/static/vendor/pdfjs/openjpeg_nowasm_fallback.js", "/static/vendor/pdfjs/pdf.js", "/static/vendor/pdfjs/pdf.worker.js"];
const allowed = new Set(ASSETS);
self.addEventListener('install', event => event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ASSETS.map(url => new Request(url,{cache:'reload',credentials:'omit'}))))));
self.addEventListener('activate', event => event.waitUntil((async () => {
    for (const key of await caches.keys()) if (key.startsWith('tracksolid-pwa-') && key !== CACHE) await caches.delete(key);
    await self.clients.claim();
})()));
self.addEventListener('fetch', event => {
    const r = event.request, u = new URL(r.url);
    if (r.method !== 'GET' || u.origin !== self.location.origin) return;
    if (r.mode === 'navigate') { event.respondWith(fetch(r,{cache:'no-store'}).catch(async () => (await caches.open(CACHE)).match('/static/offline.html'))); return; }
    if (!u.search && allowed.has(u.pathname)) { event.respondWith((async () => (await caches.open(CACHE)).match(r).then(hit => hit || fetch(r)))()); return; }
    if (!u.pathname.startsWith('/static/')) event.respondWith(fetch(r,{cache:'no-store'}));
});
