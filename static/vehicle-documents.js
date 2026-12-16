/* Números y enlaces privados de CONTROL_DOCUMENTACION, asociados por unidad. */
(() => {
    const records=new Map();
    let ready=false, stale=false, busy=false;
    const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const unit=value=>window.HPFuel.unit(value);
    function pdfUrl(id,kind) {
        return '/api/documentos-vehiculos/'+encodeURIComponent(unit(id))+'/'+kind+'/pdf';
    }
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
            return `<div class="hp-document"><dt>${title}</dt><dd>${url ? `<a href="${pdfUrl(id,key)}" data-document-open data-document-title="${escape(title+' · '+id+' · '+(number || 'Documento'))}" aria-haspopup="dialog" aria-label="${title}: ${escape(number || 'Abrir documento')}. Ver documento" title="Ver documento en esta página">${number?value:'Ver documento'}</a>` : value}</dd></div>`;
        }).join('')}</dl>${stale?'<p class="hp-documents-note">Documentos sin actualizar</p>':''}`;
    }
    function render(container=document) {
        container.querySelectorAll('[data-document-unit]').forEach(element=>{element.innerHTML=markup(unit(element.dataset.documentUnit));});
    }
    let viewer, opener;
    function openDocument(link) {
        const target=new URL(link.href,window.location.origin);
        if(target.origin!==window.location.origin || !/^\/api\/documentos-vehiculos\/U-\d{2,}\/(tarjeta|poliza)\/pdf$/.test(target.pathname))return;
        const url=target.pathname;
        if(!viewer) {
            viewer=document.createElement('dialog');
            viewer.className='hp-document-viewer';
            viewer.setAttribute('aria-labelledby','hpDocumentTitle');
            viewer.innerHTML='<div class="hp-document-window"><header class="hp-document-toolbar"><h2 id="hpDocumentTitle"></h2><div class="hp-document-actions"><a class="hp-document-download" download>Descargar PDF</a><button type="button" class="hp-document-close" aria-label="Cerrar documento" autofocus>Cerrar ×</button></div></header><p class="hp-document-loading" role="status">Cargando documento…</p><iframe class="hp-document-frame" title="Vista previa del documento" referrerpolicy="same-origin"></iframe></div>';
            document.body.append(viewer);
            viewer.querySelector('.hp-document-close').addEventListener('click',()=>viewer.close());
            viewer.addEventListener('click',event=>{if(event.target===viewer)viewer.close();});
            viewer.addEventListener('close',()=>{
                viewer.querySelector('iframe').removeAttribute('src');
                document.documentElement.classList.remove('hp-document-open');
                if(opener?.isConnected)opener.focus({preventScroll:true});
            });
            window.addEventListener('message',event=>{
                if(event.origin===window.location.origin && event.source===viewer.querySelector('iframe').contentWindow && ['hp-pdf-rendered','hp-pdf-error'].includes(event.data?.type))viewer.querySelector('.hp-document-loading').hidden=true;
            });
        }
        opener=link;
        const title=link.dataset.documentTitle || 'Documento del vehículo';
        viewer.querySelector('h2').textContent=title;
        viewer.querySelector('.hp-document-download').href=url+'?descargar=1';
        viewer.querySelector('.hp-document-loading').hidden=false;
        viewer.querySelector('iframe').title=title;
        viewer.querySelector('iframe').src=url.replace(/\/pdf$/,'/visor');
        if(!viewer.open)viewer.showModal();
        document.documentElement.classList.add('hp-document-open');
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
        document.addEventListener('click',event=>{
            const link=event.target.closest('a[data-document-open]');
            if(!link || event.button!==0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)return;
            event.preventDefault();openDocument(link);
        });
        render();load('initial');
        setInterval(()=>{if(!document.hidden && navigator.onLine)load();},60000);
        document.getElementById('refreshButton')?.addEventListener('click',()=>load('manual'));
        document.addEventListener('visibilitychange',()=>{if(!document.hidden && navigator.onLine)load();});
    }
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
