/* TANQUE_LLEGADA de Google Sheets. No sustituye ni estima la telemetría del GPS. */
(() => {
    const levels = new Map();
    let ready=false, stale=false, busy=false;
    const escape = value => String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    function unit(value) {
        const match=String(value || '').toUpperCase().match(/(?:^|[^A-Z0-9])U[\s-]*0*(\d+)(?=[^0-9]|$)/);
        return match ? 'U-'+match[1].padStart(2,'0') : '';
    }
    function parse(value) {
        const text=String(value ?? '').trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/\s+/g,'').replace(',','.');
        let percent=null, label=String(value ?? '').trim();
        if(['lleno','full'].includes(text)){percent=100;label='Lleno';}
        else if(['vacio','empty','0'].includes(text)){percent=0;label='Vacío';}
        else {
            const fractions={'½':'1/2','¼':'1/4','¾':'3/4','⅛':'1/8','⅜':'3/8','⅝':'5/8','⅞':'7/8'};
            const normalized=fractions[text] || text, fraction=normalized.match(/^(\d+)\/(\d+)$/), percentage=normalized.match(/^(\d+(?:\.\d+)?)%$/);
            if(fraction && +fraction[2]>0 && +fraction[1]<=+fraction[2]){percent=100*+fraction[1]/+fraction[2];label=normalized;}
            else if(percentage && +percentage[1]<=100)percent=+percentage[1];
            else if(/^(?:0(?:\.\d+)?|1(?:\.0+)?)$/.test(normalized))percent=+normalized*100;
        }
        if(percent===null)return{percent:null,label:'Sin dato',tone:'unknown'};
        return {percent:Math.round(percent*10)/10,label,tone:percent<=25?'low':percent<=50?'medium':'good'};
    }
    function slot(value,mode='gauge') {
        return `<div class="hp-fuel-slot" data-fuel-unit="${escape(unit(value))}" data-fuel-mode="${mode==='bar'?'bar':'gauge'}"></div>`;
    }
    function markup(value,mode) {
        const id=unit(value), data=parse(levels.get(id));
        const percent=data.percent, available=percent!==null;
        const label=available ? `${data.label} · ${percent}%` : ready?'Sin dato':'Consultando…';
        const note=stale?'Registro sin actualizar':'Último tanque registrado';
        if(mode==='bar')return `<div class="hp-fuel-bar hp-fuel-${data.tone}" title="${note}"><div class="hp-fuel-bar-label"><span>Combustible</span><b>${escape(label)}</b></div><div class="hp-fuel-track" role="${available?'meter':'img'}" aria-label="Combustible registrado ${escape(id)}: ${escape(label)}" ${available?`aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"`:''}><span style="width:${percent ?? 0}%"></span></div><small>${note}</small></div>`;
        return `<div class="hp-fuel-gauge hp-fuel-${data.tone}" role="img" aria-label="Combustible registrado ${escape(id)}: ${escape(label)}" title="${note}"><svg viewBox="0 0 120 100" aria-hidden="true"><path class="hp-fuel-arc" d="M12 64 A48 48 0 0 1 108 64" pathLength="100"/>${available?`<path class="hp-fuel-fill" d="M12 64 A48 48 0 0 1 108 64" pathLength="100" stroke-dasharray="${percent} 100"/><path class="hp-fuel-needle" d="M60 64 L22 64" transform="rotate(${percent*1.8} 60 64)"/><circle class="hp-fuel-pivot" cx="60" cy="64" r="4"/>`:''}<text x="11" y="80">E</text><text x="105" y="80">F</text><text class="hp-fuel-number" x="60" y="88">${available?percent+'%':'—'}</text></svg><strong>${escape(available?data.label:ready?'Sin dato':'Consultando…')}</strong><small>${stale?'Sin actualizar':'Tanque registrado'}</small></div>`;
    }
    function render(container=document) {
        container.querySelectorAll('[data-fuel-unit]').forEach(element=>{element.innerHTML=markup(element.dataset.fuelUnit,element.dataset.fuelMode);});
    }
    async function load(mode='auto') {
        if(busy)return;
        busy=true;const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),45000);
        try {
            const query=mode==='initial'?'inicial':mode==='manual'?'1':'auto';
            const response=await fetch('/api/combustible?actualizar='+query,{cache:'no-store',credentials:'same-origin',signal:controller.signal});
            const data=await response.json();
            if(!response.ok || !Array.isArray(data.combustible))throw new Error('No se pudo actualizar el combustible.');
            levels.clear();data.combustible.forEach(row=>{const id=unit(row.unidad);if(id)levels.set(id,row.tanque);});
            stale=Boolean(data._conexion?.desactualizado);ready=true;
        } catch(_){stale=true;ready=true;}
        finally {clearTimeout(timer);busy=false;render();}
    }
    window.HPFuel={unit,parse,slot,render,load};
    if(typeof document==='undefined')return;
    function start() {
        render();load('initial');
        setInterval(()=>{if(!document.hidden && navigator.onLine)load();},60000);
        document.getElementById('refreshButton')?.addEventListener('click',()=>load('manual'));
        document.addEventListener('visibilitychange',()=>{if(!document.hidden && navigator.onLine)load();});
    }
    if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
