import {getDocument, GlobalWorkerOptions} from '/static/vendor/pdfjs/pdf.js';

GlobalWorkerOptions.workerSrc='/static/vendor/pdfjs/pdf.worker.js';
const status=document.getElementById('pdfStatus'),pages=document.getElementById('pdfCanvasPages');
const controls=['pdfSmaller','pdfLarger','pdfFit'].map(id=>document.getElementById(id));
let pdf, zoom=1, revision=0, observer, resizeTimer;
const tasks=new Set();

async function display() {
    const version=++revision;
    observer?.disconnect();
    const previous=[...tasks];
    previous.forEach(task=>task.cancel());
    await Promise.allSettled(previous.map(task=>task.promise));
    if(version!==revision)return;
    pages.replaceChildren();
    document.getElementById('pdfZoom').textContent=zoom===1?'Ajustado':Math.round(zoom*100)+'%';
    observer=new IntersectionObserver(entries=>{
        for(const entry of entries)if(entry.isIntersecting){observer.unobserve(entry.target);paint(entry.target,version);}
    },{rootMargin:'400px'});
    const width=Math.max(260,document.documentElement.clientWidth-24);
    for(let number=1;number<=pdf.numPages;number++) {
        if(version!==revision)return;
        const page=await pdf.getPage(number);
        if(version!==revision)return;
        const original=page.getViewport({scale:1});
        const scale=Math.min(2,width/original.width)*zoom;
        const viewport=page.getViewport({scale});
        const frame=document.createElement('section');frame.className='pdf-page';
        frame.setAttribute('aria-label','Página '+number+' de '+pdf.numPages);
        frame.style.width=Math.floor(viewport.width)+'px';frame.style.height=Math.floor(viewport.height)+'px';
        frame.pdfPage=page;frame.pdfViewport=viewport;
        pages.append(frame);
        if(number===1)await paint(frame,version);else observer.observe(frame);
    }
}

async function paint(frame,version) {
    if(version!==revision || frame.childElementCount)return;
    const canvas=document.createElement('canvas'),viewport=frame.pdfViewport;
    const ratio=Math.min(window.devicePixelRatio || 1,2);
    canvas.width=Math.floor(viewport.width*ratio);canvas.height=Math.floor(viewport.height*ratio);
    canvas.style.width=Math.floor(viewport.width)+'px';canvas.style.height=Math.floor(viewport.height)+'px';
    canvas.setAttribute('role','img');canvas.setAttribute('aria-label',frame.getAttribute('aria-label'));
    frame.append(canvas);
    const task=frame.pdfPage.render({canvasContext:canvas.getContext('2d'),viewport,transform:ratio===1?null:[ratio,0,0,ratio,0,0]});
    tasks.add(task);
    try {
        await task.promise;
        if(version===revision){status.hidden=true;window.parent.postMessage({type:'hp-pdf-rendered'},window.location.origin);}
    } catch(error) {
        if(error.name!=='RenderingCancelledException'){status.hidden=false;status.textContent='No se pudo dibujar esta página del PDF.';status.className='error';}
    } finally {tasks.delete(task);}
}

try {
    const response=await fetch(document.body.dataset.pdfUrl,{cache:'no-store',credentials:'same-origin'});
    if(!response.ok){const problem=await response.json().catch(()=>({}));throw new Error(problem.error || 'No se pudo cargar el documento. Comprueba tu sesión y vuelve a intentarlo.');}
    const bytes=new Uint8Array(await response.arrayBuffer());
    pdf=await getDocument({data:bytes,isEvalSupported:false,useSystemFonts:true,useWasm:false,wasmUrl:'/static/vendor/pdfjs/'}).promise;
    document.getElementById('pdfPages').textContent=pdf.numPages+(pdf.numPages===1?' página':' páginas');
    controls.forEach(button=>button.disabled=false);
    document.getElementById('pdfSmaller').addEventListener('click',()=>{zoom=Math.max(.5,zoom-.25);display();});
    document.getElementById('pdfLarger').addEventListener('click',()=>{zoom=Math.min(2.5,zoom+.25);display();});
    document.getElementById('pdfFit').addEventListener('click',()=>{zoom=1;display();});
    window.addEventListener('resize',()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(display,200);});
    await display();
} catch(error) {
    status.hidden=false;status.className='error';status.textContent=error.message || 'No se pudo abrir el PDF.';
    window.parent.postMessage({type:'hp-pdf-error'},window.location.origin);
}
