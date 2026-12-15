(() => {
    const form=document.getElementById('permissionsForm');
    if(!form)return;
    const status=document.getElementById('permissionsStatus'), save=document.getElementById('permissionsSave');
    let busy=false;
    form.addEventListener('submit',async event=>{
        event.preventDefault(); if(busy)return;
        const permisos={};
        form.querySelectorAll('[data-role]').forEach(input=>{
            (permisos[input.dataset.role] ||= {})[input.dataset.module]=input.checked;
        });
        busy=true;save.disabled=true;save.textContent='Guardando…';status.hidden=false;status.textContent='Guardando permisos…';
        const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),45000);
        try {
            const response=await fetch('/api/permisos',{method:'PUT',cache:'no-store',credentials:'same-origin',signal:controller.signal,
                headers:{'Content-Type':'application/json','X-CSRF-Token':form.dataset.csrf},body:JSON.stringify({permisos})});
            const data=await response.json(); if(!response.ok)throw new Error(data.error || 'No se pudieron guardar los permisos.');
            status.textContent=data.mensaje;
        } catch(error) { status.textContent=error.name==='AbortError'?'No se pudo confirmar el guardado. Recarga para verificar los permisos.':error.message; }
        finally { clearTimeout(timer);busy=false;save.disabled=false;save.textContent='Guardar permisos'; }
    });
})();
