// Gera os quadros animados de cada slide do vídeo: node quadros.js full
const {chromium}=require('playwright');const fs=require('fs');
const slides=JSON.parse(fs.readFileSync('slides.json'));const cx=JSON.parse(fs.readFileSync('caixas.json'));
const modo=process.argv[2]||'teste';const FPS=30,DUR=1.8;
const uni=bs=>{const x=Math.min(...bs.map(b=>b.x)),y=Math.min(...bs.map(b=>b.y)),X=Math.max(...bs.map(b=>b.x+b.width)),Y=Math.max(...bs.map(b=>b.y+b.height));return{x,y,width:X-x,height:Y-y}};
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1920,height:1080}});
let n=0;const total=slides.filter(s=>!s.tipo).length;
for(const [i,s] of slides.entries()){
  const d={...s};if(!s.tipo){n++;d.n=n;d.total=total;if(s.caixa){const bs=cx[s.caixa];d.box=s.caixa_idx!==undefined?bs[s.caixa_idx]:(s.caixa==='06-equipamentos'||s.caixa==='12-termo-detalhe'||s.caixa==='08-equipamento-detalhe'?bs[s.caixa==='08-equipamento-detalhe'?1:0]:uni(bs))}}
  await p.goto('file://'+__dirname+'/slide.html?d='+encodeURIComponent(JSON.stringify(d)));await p.evaluate(()=>document.fonts.ready);
  await p.waitForFunction(()=>[...document.images].every(i=>i.complete));
  const dir=`quadros/s${String(i).padStart(2,'0')}`;fs.mkdirSync(dir,{recursive:true});
  const N=modo==='teste'?1:Math.round(DUR*FPS);
  for(let f=0;f<N;f++){const t=modo==='teste'?DUR*1000:f*1000/FPS;
    await p.evaluate(t=>document.getAnimations().forEach(a=>{a.pause();a.currentTime=t}),t);
    await p.screenshot({path:`${dir}/f${String(f).padStart(3,'0')}.png`});}
}
await b.close()})();
