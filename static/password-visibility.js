/* Control local de visibilidad: nunca guarda ni transmite contraseñas. */
(() => {
    const openEye = '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>';
    const closedEye = '<path d="m3 3 18 18M10.6 5.1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-3 3.7M6.3 6.3A20 20 0 0 0 2 12s3.5 7 10 7a12 12 0 0 0 5.7-1.7M9.9 9.9a3 3 0 0 0 4.2 4.2"/>';
    const controls = new Map();
    function setVisible(input, button, visible) {
        input.type = visible ? 'text' : 'password';
        const label = input.dataset.passwordLabel || 'contraseña';
        const action = `${visible ? 'Ocultar' : 'Mostrar'} ${label}`;
        button.setAttribute('aria-label', action);
        button.setAttribute('aria-pressed', String(visible));
        button.title = action;
        button.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${visible ? closedEye : openEye}</svg>`;
    }
    for (const [index, input] of [...document.querySelectorAll('input[type="password"]')].entries()) {
        if (!input.id) input.id = `hpPassword${index + 1}`;
        const wrapper = document.createElement('span'); wrapper.className = 'hp-password-field';
        input.before(wrapper); wrapper.append(input);
        const button = document.createElement('button'); button.type = 'button'; button.className = 'hp-password-eye';
        button.setAttribute('aria-controls', input.id); wrapper.append(button);
        setVisible(input, button, false); controls.set(input, button);
        button.addEventListener('click', event => {
            event.preventDefault();
            setVisible(input, button, input.type === 'password');
        });
    }
    function hideWithin(container) {
        for (const [input, button] of controls) if (container.contains(input)) setVisible(input, button, false);
    }
    document.querySelectorAll('form').forEach(form => form.addEventListener('reset', () => hideWithin(form)));
    document.querySelectorAll('dialog').forEach(dialog => dialog.addEventListener('close', () => hideWithin(dialog)));
    addEventListener('pagehide', () => hideWithin(document));
})();
