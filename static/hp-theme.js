/* Tema compartido, aplicado antes de pintar la página. */
(() => {
    const root = document.documentElement;
    const icons = {
        dark: '<path d="M20.5 13.3A8.5 8.5 0 0 1 10.7 3.5a8.5 8.5 0 1 0 9.8 9.8Z"/>',
        light: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>'
    };
    function paintButton() {
        const button = document.getElementById('hpTheme');
        if (!button) return;
        const next = root.dataset.hpTheme === 'dark' ? 'light' : 'dark';
        const label = next === 'light' ? 'Activar tema claro' : 'Activar tema oscuro';
        button.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[next]}</svg>`;
        button.setAttribute('aria-label', label); button.title = label;
        button.onclick = () => apply(next, true);
    }
    function apply(value, save = false) {
        const theme = value === 'light' ? 'light' : 'dark';
        root.dataset.hpTheme = theme;
        root.style.colorScheme = theme;
        const meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.content = theme === 'dark' ? '#171c20' : '#f2f5f6';
        if (save) { try { localStorage.setItem('hp-theme', theme); } catch (_) {} }
        paintButton();
        if (save) window.dispatchEvent(new Event('hp-theme-change'));
    }
    let initial = 'dark';
    try { initial = localStorage.getItem('hp-theme') || initial; } catch (_) {}
    apply(initial);
    document.addEventListener('DOMContentLoaded', () => apply(root.dataset.hpTheme));
    window.addEventListener('storage', event => { if (event.key === 'hp-theme') apply(event.newValue); });
})();
