const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},URL,setTimeout,clearTimeout,AbortController};vm.createContext(context);
vm.runInContext(fs.readFileSync('static/fuel-levels.js','utf8'),context);
vm.runInContext(fs.readFileSync('static/vehicle-documents.js','utf8'),context);
const docs=context.window.HPDocuments;
for(const value of ['javascript:alert(1)','data:text/html,test','http://example.com','https://user:password@example.com'])assert.equal(docs.safeUrl(value),'');
assert.equal(docs.safeUrl('https://example.com/file.pdf?a=1&b=2'),'https://example.com/file.pdf?a=1&b=2');
const element={dataset:{documentUnit:'U-01'},innerHTML:''};
context.document={querySelectorAll:()=>[element]};
context.fetch=async()=>({ok:true,json:async()=>({documentos:[{unidad:'U-01',tarjeta:'00123',tarjeta_url:'https://example.com/card.pdf?a=1&b=2',poliza:'<script>test</script>',poliza_url:'javascript:alert(1)'}]})});
(async()=>{
 await docs.load('initial');
 assert(element.innerHTML.includes('00123'));
 assert(element.innerHTML.includes('https://example.com/card.pdf?a=1&amp;b=2'));
 assert(element.innerHTML.includes('target="_blank" rel="noopener noreferrer"'));
 assert(element.innerHTML.includes('&lt;script&gt;test&lt;/script&gt;'));
 assert(!element.innerHTML.includes('javascript:'));
 console.log('Documentos: asociación, números, enlaces HTTPS, apertura independiente y texto protegido verificados.');
})().catch(error=>{console.error(error);process.exitCode=1;});
