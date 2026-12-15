/* Alta de usuarios desde Configuración; sin almacenar contraseñas en el navegador. */
(() => {
    const form = document.getElementById('createUserForm');
    if (!form) return;
    const password = document.getElementById('userPassword');
    const confirm = document.getElementById('userPasswordConfirm');
    const status = document.getElementById('userCreateStatus');
    const submit = document.getElementById('userCreateSubmit');
    let busy = false;
    const message = (text, error) => {
        status.textContent = text; status.hidden = false;
        status.classList.toggle('is-error', Boolean(error));
    };
    const match = () => confirm.setCustomValidity(confirm.value && confirm.value !== password.value ? 'Las contraseñas no coinciden.' : '');
    password.addEventListener('input', match); confirm.addEventListener('input', match);
    document.getElementById('userShowPassword').addEventListener('change', event => {
        password.type = confirm.type = event.target.checked ? 'text' : 'password';
    });
    form.addEventListener('submit', async event => {
        event.preventDefault(); match();
        if (busy || !form.reportValidity()) return;
        busy = true; submit.disabled = true; submit.textContent = 'Guardando…';
        form.setAttribute('aria-busy', 'true'); message('Guardando el usuario…', false);
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 45000);
        try {
            const response = await fetch('/api/usuarios', {
                method:'POST', credentials:'same-origin', cache:'no-store', signal:controller.signal,
                headers:{'Content-Type':'application/json','X-CSRF-Token':form.dataset.csrf},
                body:JSON.stringify({nombre:form.elements.nombre.value.trim(),correo:form.elements.correo.value.trim(),password:password.value,rol:form.elements.rol.value})
            });
            if (response.status === 401) throw new Error('Tu sesión terminó. Vuelve a iniciar sesión.');
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'No se pudo crear el usuario.');
            message(`Usuario ${data.usuario.name} creado. Ya puede entrar con ${data.usuario.email}.`, false);
            await loadUsers();
            form.reset(); password.type = confirm.type = 'password'; confirm.setCustomValidity('');
            status.focus({preventScroll:true});
        } catch (error) {
            message(error.name === 'AbortError' ? 'No se pudo confirmar el guardado. Verifica antes de volver a intentarlo con el mismo correo.' : error.message, true);
            status.focus({preventScroll:true});
        } finally {
            clearTimeout(timer); busy = false; submit.disabled = false; submit.textContent = 'Crear usuario';
            form.removeAttribute('aria-busy');
        }
    });

    const list = document.getElementById('usersList');
    const listStatus = document.getElementById('usersListStatus');
    const reload = document.getElementById('usersReload');
    const dialog = document.getElementById('userEditDialog');
    const edit = document.getElementById('editUserForm');
    const editStatus = document.getElementById('editUserStatus');
    const roles = {administrador:'Administrador',logistica:'Logística',direccion:'Dirección',empleado:'Empleado'};
    let selected = null, editing = false, current = '';
    async function api(method, body, url='/api/usuarios') {
        const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 60000);
        try {
            const response = await fetch(url, {method,cache:'no-store',credentials:'same-origin',signal:controller.signal,
                headers:{'Content-Type':'application/json','X-CSRF-Token':form.dataset.csrf}, ...(body ? {body:JSON.stringify(body)} : {})});
            const data = await response.json();
            if (!response.ok) throw new Error(response.status===401 ? 'Tu sesión terminó. Vuelve a iniciar sesión.' : data.error || 'No se pudo completar la operación.');
            return data;
        } catch(error) {
            if(error.name==='AbortError') throw new Error('No se pudo confirmar la operación. Actualiza la lista antes de reintentar.');
            throw error;
        } finally {clearTimeout(timer);}
    }
    function element(tag, text, className) {
        const node=document.createElement(tag); if(text) node.textContent=text; if(className) node.className=className; return node;
    }
    async function loadUsers() {
        reload.disabled=true; listStatus.hidden=false; listStatus.textContent='Consultando usuarios…';
        try {
            const data=await api('GET'); current=data.actual; list.replaceChildren();
            document.getElementById('usersCount').textContent=`(${data.usuarios.length})`;
            for(const user of data.usuarios) {
                const row=element('article','', 'users-row'), identity=element('div','', 'users-identity');
                identity.append(element('strong',user.name+(user.email===current?' · Tú':'')),element('small',user.email));
                const actions=element('div','', 'users-row-actions'), change=element('button','Editar'), remove=element('button','Eliminar','users-delete'), reset=element('button','Cambiar contraseña');
                reset.type='button'; reset.setAttribute('aria-label',`Cambiar contraseña de ${user.name}`);
                reset.addEventListener('click',()=>openPassword(user));
                change.type=remove.type='button'; change.setAttribute('aria-label',`Editar a ${user.name}`); remove.setAttribute('aria-label',`Eliminar a ${user.name}`);
                remove.disabled=user.email===current; if(remove.disabled) remove.title='No puedes eliminar tu propia cuenta';
                change.addEventListener('click',()=>{
                    selected=user; edit.elements.nombre.value=user.name; edit.elements.correo.value=user.email; edit.elements.rol.value=user.role;
                    editStatus.hidden=true; dialog.showModal();
                });
                remove.addEventListener('click',async()=>{
                    if(!window.confirm(`¿Eliminar a ${user.name} (${user.email})? Se retirará su acceso a la aplicación.`)) return;
                    remove.disabled=change.disabled=true;
                    try {await api('DELETE',{correo_original:user.email}); await loadUsers(); listStatus.hidden=false; listStatus.textContent='Usuario eliminado.';}
                    catch(error){listStatus.hidden=false; listStatus.textContent=error.message;}
                    finally {remove.disabled=change.disabled=false;}
                });
                actions.append(change,reset,remove); row.append(identity,element('span',roles[user.role]||user.role,'users-role'),actions); list.append(row);
            }
            listStatus.textContent=data.usuarios.length?'':'No hay usuarios registrados.'; listStatus.hidden=Boolean(data.usuarios.length);
        } catch(error) {listStatus.textContent=error.message;}
        finally {reload.disabled=false;}
    }
    const closeEdit=()=>{if(!editing)dialog.close();};
    document.getElementById('editUserClose').addEventListener('click',closeEdit);
    document.getElementById('editUserCancel').addEventListener('click',closeEdit);
    dialog.addEventListener('cancel',event=>{if(editing)event.preventDefault();});
    edit.addEventListener('submit',async event=>{
        event.preventDefault(); if(editing || !selected || !edit.reportValidity())return;
        editing=true; const save=document.getElementById('editUserSave'); save.disabled=true; save.textContent='Guardando…'; editStatus.hidden=true;
        try {
            const result=await api('PATCH',{correo_original:selected.email,nombre:edit.elements.nombre.value.trim(),correo:edit.elements.correo.value.trim(),rol:edit.elements.rol.value});
            if(result.iniciar_sesion){window.location.assign('/login');return;}
            dialog.close(); await loadUsers(); listStatus.hidden=false; listStatus.textContent='Usuario actualizado.';
        } catch(error){editStatus.hidden=false; editStatus.textContent=error.message;}
        finally {editing=false;save.disabled=false;save.textContent='Guardar cambios';}
    });
    const passwordDialog=document.getElementById('userPasswordDialog');
    const passwordForm=document.getElementById('passwordUserForm');
    const passwordStatus=document.getElementById('passwordUserStatus');
    let passwordTarget=null, passwordBusy=false;
    function clearPassword() {
        passwordForm.reset(); passwordForm.elements.password.type=passwordForm.elements.confirmPassword.type='password';
        passwordForm.elements.confirmPassword.setCustomValidity(''); passwordTarget=null;
    }
    function openPassword(user) {
        clearPassword(); passwordTarget=user;
        document.getElementById('passwordUserIdentity').textContent=`${user.name} · ${user.email}`;
        passwordStatus.hidden=true; passwordDialog.showModal();
    }
    const closePassword=()=>{if(!passwordBusy)passwordDialog.close();};
    document.getElementById('passwordUserClose').addEventListener('click',closePassword);
    document.getElementById('passwordUserCancel').addEventListener('click',closePassword);
    passwordDialog.addEventListener('close',clearPassword);
    passwordDialog.addEventListener('cancel',event=>{if(passwordBusy)event.preventDefault();});
    document.getElementById('passwordUserShow').addEventListener('change',event=>{
        passwordForm.elements.password.type=passwordForm.elements.confirmPassword.type=event.target.checked?'text':'password';
    });
    const matchPassword=()=>passwordForm.elements.confirmPassword.setCustomValidity(passwordForm.elements.confirmPassword.value && passwordForm.elements.password.value!==passwordForm.elements.confirmPassword.value?'Las contraseñas no coinciden.':'');
    passwordForm.addEventListener('input',matchPassword);
    passwordForm.addEventListener('submit',async event=>{
        event.preventDefault(); matchPassword();
        if(passwordBusy || !passwordTarget || !passwordForm.reportValidity())return;
        passwordBusy=true; const save=document.getElementById('passwordUserSave'); save.disabled=true; save.textContent='Guardando…'; passwordStatus.hidden=true;
        try {
            const result=await api('PUT',{correo_original:passwordTarget.email,password:passwordForm.elements.password.value,confirmPassword:passwordForm.elements.confirmPassword.value},'/api/usuarios/password');
            passwordDialog.close(); clearPassword();
            if(result.iniciar_sesion){window.location.assign('/login');return;}
            listStatus.hidden=false; listStatus.textContent=result.mensaje;
        } catch(error){passwordStatus.hidden=false; passwordStatus.textContent=error.message;}
        finally {passwordBusy=false;save.disabled=false;save.textContent='Guardar contraseña';}
    });
    reload.addEventListener('click',loadUsers);
    loadUsers();
})();
