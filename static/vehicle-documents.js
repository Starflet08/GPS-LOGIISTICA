/* Números y enlaces privados de CONTROL_DOCUMENTACION, asociados por unidad. */
(() => {
    const records=new Map();
    let ready=false, stale=false, busy=false;
    const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const unit=value=>window.HPFuel.unit(value);
    function safeUrl(value) {
        try { const u=new URL(value); return u.protocol==='https:' && !u.username && !u.password ? u.href : ''; }
        catch (_) { return ''; }
    }
    function slot(value,style='normal') {
        return `<section class="hp-vehicle-documents" data-document-unit="${escape(unit(value))}" data-doc-style="${style==='compact'?'compact':'normal'}" aria-label="Documentos del vehículo"></section>`;
    }
    function markup(id) {
        const row=records.get(id) || {};
        const fields=[['Tarjeta de circulación','tarjeta'],['Póliza de seguro','poliza']];
        return `<dl class="hp-documents-list">${fields.map(([title,key])=>{
            const number=String(row[key] || '').trim(), url=safeUrl(row[key+'_url']);
            const value=number ? escape(number) : ready?'Sin registro':'Consultando…';
            return `<div class="hp-document"><dt>${title}</dt><dd>${url ? `<a href="${escape(url)}" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-label="${title}: ${escape(number || 'Abrir documento')}. Abrir documento" title="Abrir documento para descargar">${number?value:'Abrir documento'} ↗</a>` : value}</dd></div>`;
        }).join('')}</dl>${stale?'<p class="hp-documents-note">Documentos sin actualizar</p>':''}`;
    }
    function render(container=document) {
        container.querySelectorAll('[data-document-unit]').forEach(element=>{element.innerHTML=markup(unit(element.dataset.documentUnit));});
    }
    async function load(mode='auto') {
        if(busy)return;
        busy=true;
        const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),45000);
        try {
            const query=mode==='initial'?'inicial':mode==='manual'?'1':'auto';
            const response=await fetch('/api/documentos-vehiculos?actualizar='+query,{cache:'no-store',credentials:'same-origin',signal:controller.signal});
            const data=await response.json();
            if(!response.ok || !Array.isArray(data.documentos))throw new Error('No se pudieron consultar los documentos.');
            records.clear();data.documentos.forEach(row=>{const id=unit(row.unidad);if(id)records.set(id,row);});
            stale=Boolean(data._conexion?.desactualizado);ready=true;
        } catch (_) { stale=true;ready=true; }
        finally { clearTimeout(timer);busy=false;render(); }
    }
    window.HPDocuments={slot,render,load,safeUrl};
    if(typeof document==='undefined')return;
    function start() {
        render();load('initial');
        setInterval(()=>{if(!document.hidden && navigator.onLine)load();},60000);
        document.getElementById('refreshButton')?.addEventListener('click',()=>load('manual'));
        document.addEventListener('visibilitychange',()=>{if(!document.hidden && navigator.onLine)load();});
    }
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
